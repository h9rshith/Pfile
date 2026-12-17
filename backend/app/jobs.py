"""Background job manager with isolated worker processes, real progress,
timeouts, cancellation and automatic cleanup of every temporary file.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import config
from .engines import require_engines
from .errors import EngineMissingError, PfileError
from .registry import TOOLS
from .storage import file_path_for, get_upload
from .utils import atomic_write_json, is_safe_id, read_json, sanitize_filename

ACTIVE_STATES = {"queued", "processing"}
FINAL_STATES = {"completed", "failed", "cancelled"}


@dataclass
class Job:
    id: str
    tool: str
    job_dir: Path
    timeout: int
    status: str = "queued"
    progress: int = 0
    stage: str = "Waiting for a free worker"
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    error: Optional[str] = None
    error_code: Optional[str] = None
    warnings: List[dict] = field(default_factory=list)
    summary: dict = field(default_factory=dict)
    files: List[dict] = field(default_factory=list)
    inputs: List[dict] = field(default_factory=list)
    zip_path: Optional[Path] = None
    duration_seconds: Optional[float] = None
    cancel_requested: bool = False
    process: Optional[subprocess.Popen] = None
    upload_id: str = ""
    lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    def public(self) -> dict:
        with self.lock:
            outputs = [
                {
                    "id": f["id"],
                    "name": f["name"],
                    "size": f["size"],
                    "mime": f["mime"],
                    "description": f.get("description", ""),
                    "download_url": f"/api/jobs/{self.id}/download/{f['id']}",
                }
                for f in self.files
            ]
            return {
                "id": self.id,
                "tool": self.tool,
                "status": self.status,
                "progress": int(self.progress),
                "stage": self.stage,
                "created_at": self.created_at,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "duration_seconds": self.duration_seconds,
                "error": self.error,
                "error_code": self.error_code,
                "warnings": list(self.warnings),
                "summary": dict(self.summary),
                "inputs": [{"name": i["name"], "size": i["size"], "ext": i["ext"]} for i in self.inputs],
                "outputs": outputs,
                "zip_url": f"/api/jobs/{self.id}/download-zip" if len(outputs) > 1 else None,
            }


class JobManager:
    def __init__(self) -> None:
        self.jobs: Dict[str, Job] = {}
        self._lock = threading.RLock()
        self._semaphore = threading.Semaphore(config.MAX_CONCURRENT_JOBS)
        self._stop = threading.Event()
        self._sweeper: Optional[threading.Thread] = None

    # ── setup / teardown ─────────────────────────────────────────────────────
    def startup_cleanup(self) -> None:
        """Remove orphaned temp data left by an earlier process."""
        for base in (config.JOB_DIR, config.UPLOAD_DIR, config.TMP_DIR):
            if base.is_dir():
                for entry in base.iterdir():
                    if entry.is_dir() and is_safe_id(entry.name):
                        shutil.rmtree(entry, ignore_errors=True)
                    elif entry.is_file() and entry.name.startswith("."):
                        try:
                            entry.unlink()
                        except OSError:
                            pass
        config.JOB_DIR.mkdir(parents=True, exist_ok=True)
        config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        config.TMP_DIR.mkdir(parents=True, exist_ok=True)
        if self._sweeper is None or not self._sweeper.is_alive():
            self._stop.clear()
            self._sweeper = threading.Thread(target=self._sweep_loop, name="pfile-sweeper", daemon=True)
            self._sweeper.start()

    def shutdown(self) -> None:
        self._stop.set()
        if self._sweeper is not None and self._sweeper.is_alive():
            self._sweeper.join(timeout=2)
        self._sweeper = None
        with self._lock:
            jobs = list(self.jobs.values())
        for job in jobs:
            with job.lock:
                if job.status in ACTIVE_STATES:
                    job.cancel_requested = True
                    proc = job.process
                else:
                    proc = None
            if proc and proc.poll() is None:
                self._terminate(proc)

    def _sweep_loop(self) -> None:
        while not self._stop.wait(20):
            try:
                self.cleanup_expired()
            except Exception:
                continue

    def cleanup_expired(self) -> None:
        now = time.time()
        expired: List[str] = []
        active_uploads = set()
        with self._lock:
            for job_id, job in list(self.jobs.items()):
                with job.lock:
                    if job.status in ACTIVE_STATES:
                        # Uploads referenced by active jobs are kept alive even if their TTL elapsed.
                        if job.upload_id:
                            active_uploads.add(job.upload_id)
                        continue
                    finished = job.finished_at or job.created_at
                    if now - finished > config.JOB_TTL_SECONDS:
                        expired.append(job_id)
            for job_id in expired:
                job = self.jobs.pop(job_id, None)
                if job:
                    shutil.rmtree(job.job_dir, ignore_errors=True)
        from .storage import cleanup_expired_uploads

        cleanup_expired_uploads(active_uploads)

    # ── create ───────────────────────────────────────────────────────────────
    def create_job(self, upload_id: str, tool_id: str, options: Optional[dict]) -> Job:
        tool = TOOLS.get(tool_id)
        if not tool:
            raise PfileError("That conversion tool does not exist.", "unknown_tool", 404)
        if options is None:
            options = {}
        if not isinstance(options, dict):
            raise PfileError("Conversion settings must be an object.", "bad_request", 400)
        try:
            encoded = json.dumps(options, ensure_ascii=False).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise PfileError("Conversion settings are not valid JSON.", "bad_request", 400) from exc
        if len(encoded) > config.MAX_OPTIONS_BYTES:
            raise PfileError(
                "The conversion settings (including embedded signatures or images) are too large. "
                "Use smaller annotation images and try again.",
                "options_too_large",
                413,
            )

        upload_meta = get_upload(upload_id)
        if upload_meta.get("tool") != tool_id:
            raise PfileError(
                "This upload belongs to a different tool. Start the tool again and upload your files.",
                "tool_mismatch",
                409,
            )
        count = len(upload_meta["files"])
        if count == 0:
            raise PfileError("Upload at least one file before converting.", "no_files", 400)
        if count < tool.min_files:
            raise PfileError(
                f"{tool.name} needs at least {tool.min_files} files. Add another file and try again.",
                "too_few_files",
                400,
            )
        if count > tool.max_files:
            raise PfileError(
                f"{tool.name} accepts at most {tool.max_files} files.", "too_many_files", 400
            )
        try:
            require_engines(tool.requires)
        except EngineMissingError as exc:
            raise PfileError(exc.message, exc.code, 503) from exc

        job_id = uuid.uuid4().hex
        job_dir = config.JOB_DIR / job_id
        input_dir = job_dir / config.INPUT_DIRNAME
        output_dir = job_dir / config.OUTPUT_DIRNAME
        work_dir = job_dir / config.WORK_DIRNAME
        for directory in (job_dir, input_dir, output_dir, work_dir):
            directory.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(job_dir, 0o700)
        except OSError:
            pass

        inputs: List[dict] = []
        timeout = max(15, min(tool.timeout, config.JOB_TIMEOUT_SECONDS))
        request = {
            "job_id": job_id,
            "tool": tool_id,
            "job_dir": str(job_dir),
            "output_dir": str(output_dir),
            "work_dir": str(work_dir),
            "progress_file": str(job_dir / "progress.json"),
            "inputs": inputs,
            "options": options,
        }
        request_path = job_dir / "request.json"
        job = Job(id=job_id, tool=tool_id, job_dir=job_dir, timeout=timeout, inputs=inputs, upload_id=upload_id)
        try:
            for index, item in enumerate(upload_meta["files"]):
                _meta, _target, source_path = file_path_for(upload_id, item["id"])
                dest = input_dir / f"{index:02d}_{item['id']}.{item['ext']}"
                shutil.copyfile(source_path, dest)
                inputs.append(
                    {
                        "path": str(dest),
                        "name": item["name"],
                        "ext": item["ext"],
                        "size": dest.stat().st_size,
                        "kind": item.get("kind"),
                    }
                )
            atomic_write_json(request_path, request)
            try:
                os.chmod(request_path, 0o600)
            except OSError:
                pass
        except PfileError:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise
        except OSError as exc:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise PfileError(
                "The uploaded file could not be prepared for conversion. Upload it again.",
                "upload_unavailable",
                409,
            ) from exc

        with self._lock:
            self.jobs[job_id] = job
        thread = threading.Thread(target=self._supervise, args=(job, request_path), name=f"pfile-job-{job_id[:8]}", daemon=True)
        thread.start()
        return job

    def get_job(self, job_id: str) -> Job:
        if not is_safe_id(job_id):
            raise PfileError("Job not found. It may have expired.", "not_found", 404)
        with self._lock:
            job = self.jobs.get(job_id)
        if job is None:
            raise PfileError("Job not found. It may have expired or the server restarted.", "not_found", 404)
        return job

    # ── supervision ──────────────────────────────────────────────────────────
    @staticmethod
    def _terminate(proc: subprocess.Popen) -> None:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except Exception:
            try:
                proc.terminate()
            except Exception:
                pass
        try:
            proc.wait(timeout=4)
        except Exception:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            try:
                proc.wait(timeout=2)
            except Exception:
                pass

    def _finish_cancelled(self, job: Job) -> None:
        with job.lock:
            if job.status != "cancelled":
                job.status = "cancelled"
                job.stage = "Cancelled"
                job.finished_at = time.time()
                job.progress = min(job.progress, 99)
                job.error = None
                job.error_code = None

    def _supervise(self, job: Job, request_path: Path) -> None:
        job_dir = job.job_dir
        result_path = job_dir / "result.json"
        progress_path = job_dir / "progress.json"
        log_path = job_dir / "worker.log"
        rc: Optional[int] = None
        timed_out = False
        try:
            with self._semaphore:
                with job.lock:
                    if job.cancel_requested or job.status == "cancelled":
                        self._finish_cancelled(job)
                        return
                    job.status = "processing"
                    job.started_at = time.time()
                    job.progress = 2
                    job.stage = "Starting conversion worker"
                env = os.environ.copy()
                existing_pythonpath = env.get("PYTHONPATH", "")
                env["PYTHONPATH"] = str(config.BACKEND_DIR) + (os.pathsep + existing_pythonpath if existing_pythonpath else "")
                env["PYTHONUNBUFFERED"] = "1"
                env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
                cmd = [sys.executable, "-m", "app.worker", str(request_path)]
                with open(log_path, "wb") as log_handle:
                    try:
                        proc = subprocess.Popen(
                            cmd,
                            cwd=str(config.BACKEND_DIR),
                            env=env,
                            stdin=subprocess.DEVNULL,
                            stdout=log_handle,
                            stderr=subprocess.STDOUT,
                            start_new_session=True,
                        )
                    except OSError:
                        with job.lock:
                            job.status = "failed"
                            job.error = "The conversion worker could not be started. Check the server configuration."
                            job.error_code = "worker_start_failed"
                            job.stage = "Failed"
                            job.finished_at = time.time()
                        return
                    with job.lock:
                        job.process = proc
                    deadline = time.monotonic() + job.timeout
                    while True:
                        rc = proc.poll()
                        if rc is not None:
                            break
                        progress = read_json(progress_path)
                        if isinstance(progress, dict):
                            with job.lock:
                                if job.status == "processing" and not job.cancel_requested:
                                    try:
                                        value = int(progress.get("progress", job.progress))
                                    except (TypeError, ValueError):
                                        value = job.progress
                                    job.progress = max(job.progress, max(0, min(99, value)))
                                    stage = str(progress.get("stage") or "").strip()
                                    if stage:
                                        job.stage = stage[:120]
                        if job.cancel_requested:
                            self._terminate(proc)
                            rc = proc.poll()
                            break
                        if time.monotonic() > deadline:
                            timed_out = True
                            self._terminate(proc)
                            rc = proc.poll()
                            break
                        time.sleep(0.2)
                    with job.lock:
                        job.process = None
                    if job.cancel_requested:
                        self._finish_cancelled(job)
                        return

            # Worker process has exited. Decide the final state.
            if timed_out:
                with job.lock:
                    job.status = "failed"
                    job.error = (
                        f"This conversion took longer than {job.timeout} seconds and was stopped. "
                        "Try fewer pages, a lower DPI or a smaller file."
                    )
                    job.error_code = "timeout"
                    job.stage = "Timed out"
                    job.finished_at = time.time()
                return

            result = read_json(result_path)
            if not isinstance(result, dict):
                tail = ""
                try:
                    with open(log_path, "r", encoding="utf-8", errors="replace") as handle:
                        tail = handle.read()[-1800:]
                except OSError:
                    pass
                print(f"[pfile] worker for job {job.id} exited rc={rc} without a result. Log tail:\n{tail}", file=sys.stderr, flush=True)
                with job.lock:
                    job.status = "failed"
                    job.error = (
                        "The conversion worker stopped unexpectedly. The file may use an unsupported feature "
                        "or need more memory. Try a smaller file or another tool."
                    )
                    job.error_code = "worker_crashed"
                    job.stage = "Failed"
                    job.finished_at = time.time()
                return

            if result.get("status") != "completed":
                with job.lock:
                    job.status = "failed"
                    job.error = str(result.get("error") or "The conversion failed.")[:600]
                    job.error_code = str(result.get("code") or "conversion_failed")
                    job.warnings = result.get("warnings") or []
                    job.stage = "Failed"
                    job.finished_at = time.time()
                return

            # Collect and verify outputs. Paths must stay inside this job's output directory.
            files: List[dict] = []
            output_root = (job_dir / config.OUTPUT_DIRNAME).resolve()
            seen_names = set()
            for item in result.get("outputs") or []:
                try:
                    path = Path(item["path"]).resolve()
                    path.relative_to(output_root)
                except Exception:
                    continue
                if not path.is_file() or path.stat().st_size == 0:
                    continue
                name = sanitize_filename(str(item.get("name") or path.name), "output")
                if name.lower() in seen_names:
                    continue
                seen_names.add(name.lower())
                files.append(
                    {
                        "id": uuid.uuid4().hex,
                        "name": name,
                        "size": path.stat().st_size,
                        "mime": str(item.get("mime") or "application/octet-stream"),
                        "description": str(item.get("description") or "")[:200],
                        "_path": path,
                        "download_url": "",
                    }
                )
            if not files:
                with job.lock:
                    job.status = "failed"
                    job.error = "The conversion finished but no output file could be verified."
                    job.error_code = "no_output"
                    job.stage = "Failed"
                    job.finished_at = time.time()
                return

            zip_path: Optional[Path] = None
            if len(files) > 1:
                zip_path = job_dir / "pfile-download.zip"
                with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
                    for file in files:
                        bundle.write(file["_path"], file["name"])

            with job.lock:
                for file in files:
                    file["download_url"] = f"/api/jobs/{job.id}/download/{file['id']}"
                job.files = files
                job.zip_path = zip_path
                job.warnings = result.get("warnings") or []
                job.summary = result.get("summary") or {}
                job.duration_seconds = result.get("duration_seconds")
                job.progress = 100
                job.stage = "Done"
                job.status = "completed"
                job.finished_at = time.time()
        except Exception as exc:  # supervisor bug or disk error: fail safely
            print(f"[pfile] supervisor error for job {job.id}: {exc!r}", file=sys.stderr, flush=True)
            with job.lock:
                if job.status not in FINAL_STATES:
                    job.status = "failed"
                    job.error = "The conversion could not be completed because of a server error."
                    job.error_code = "internal_error"
                    job.stage = "Failed"
                    job.finished_at = time.time()
        finally:
            # Remove the request (it can contain passwords), copied inputs and work files now.
            for path in (request_path,):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
            for sub in (config.INPUT_DIRNAME, config.WORK_DIRNAME):
                shutil.rmtree(job_dir / sub, ignore_errors=True)

    # ── control ──────────────────────────────────────────────────────────────
    def cancel_job(self, job_id: str) -> Job:
        job = self.get_job(job_id)
        with job.lock:
            if job.status in FINAL_STATES:
                return job
            job.cancel_requested = True
            if job.status == "queued":
                job.status = "cancelled"
                job.stage = "Cancelled"
                job.finished_at = time.time()
                try:
                    (job.job_dir / "request.json").unlink(missing_ok=True)
                except OSError:
                    pass
            else:
                job.stage = "Cancelling"
        return job

    def delete_job(self, job_id: str) -> None:
        job = self.get_job(job_id)
        self.cancel_job(job_id)
        with job.lock:
            proc = job.process
        if proc is not None and proc.poll() is None:
            self._terminate(proc)
        with self._lock:
            self.jobs.pop(job_id, None)
        shutil.rmtree(job.job_dir, ignore_errors=True)

    def output_info(self, job_id: str, file_id: str) -> Optional[Tuple[Path, str, str]]:
        """Return (path, download name, MIME type) for a completed output, atomically."""
        job = self.get_job(job_id)
        if not is_safe_id(file_id):
            return None
        with job.lock:
            if job.status != "completed":
                return None
            match = next((f for f in job.files if f["id"] == file_id), None)
            if match is None:
                return None
            path = Path(match["_path"])
            if not path.is_file():
                return None
            return path, match["name"], match["mime"]

    def zip_path_for(self, job_id: str) -> Optional[Path]:
        job = self.get_job(job_id)
        with job.lock:
            if job.status != "completed" or job.zip_path is None:
                return None
            return job.zip_path if job.zip_path.is_file() else None


manager = JobManager()
