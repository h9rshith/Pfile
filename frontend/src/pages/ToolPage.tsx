import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { AlertCircle, ArrowLeft, ChevronRight, Clock3, Info, Loader2, Lock, RefreshCw, RotateCcw, ServerCrash, Settings2, ShieldCheck, Sparkles, X } from 'lucide-react';
import { DynamicField } from '../components/DynamicField';
import { FileList } from '../components/FileList';
import { PdfEditor, type EditOp } from '../components/PdfEditor';
import { PdfSigner, type SignatureOp } from '../components/PdfSigner';
import { PreviewModal } from '../components/PreviewModal';
import { ProgressPanel } from '../components/ProgressPanel';
import { ResultPanel } from '../components/ResultPanel';
import { UploadZone } from '../components/UploadZone';
import { useCatalog } from '../context/CatalogContext';
import {
  ApiError,
  appendFiles,
  cancelJob,
  createJob,
  discardUpload,
  errorMessage,
  getJob,
  removeUploadFile,
  reorderUpload,
  uploadFiles,
  type Job,
  type UploadInfo,
  type UploadedFile,
} from '../lib/api';
import { addHistoryEntry, addRecentTool } from '../lib/history';
import { ACCENTS } from '../lib/theme';
import { defaultOptions, getTool, type FieldValue, type OptionValues, type ToolMeta } from '../lib/tools';
import { classNames, extList, formatBytes, pluralize } from '../lib/utils';

const ACTIVE_STATES = new Set(['queued', 'processing']);

function MissingTool() {
  return (
    <main className="section-pad flex min-h-[60vh] flex-col items-center justify-center py-20 text-center">
      <span className="inline-flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-500 dark:bg-white/[0.06] dark:text-slate-300">
        <AlertCircle className="h-7 w-7" aria-hidden="true" />
      </span>
      <h1 className="mt-5 text-2xl font-extrabold tracking-[-0.03em] text-slate-900 dark:text-white">That tool does not exist</h1>
      <p className="mt-2 max-w-md text-sm text-slate-500 dark:text-slate-400">The link may be old, or the tool name has a typo. Every working Pfile tool is listed on the home page.</p>
      <Link to="/#tools" className="btn-primary mt-6">
        <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Back to all tools
      </Link>
    </main>
  );
}

export function ToolPage() {
  const { toolId } = useParams();
  const tool = getTool(toolId);
  if (!tool) return <MissingTool />;
  return <ToolWorkspace key={tool.id} tool={tool} />;
}

function ToolWorkspace({ tool }: { tool: ToolMeta }) {
  const navigate = useNavigate();
  const catalog = useCatalog();
  const serverTool = catalog.tools[tool.id];
  const unavailable = catalog.status === 'ready' && serverTool ? !serverTool.available : false;
  const unavailableReason = serverTool?.unavailable_reason || 'A required engine is not installed on this server.';
  const maxSizeMb = catalog.health?.limits.max_file_size_mb ?? 100;
  const ttlMinutes = catalog.health?.limits.job_ttl_minutes ?? 60;
  const accent = ACCENTS[tool.accent] ?? ACCENTS.blue;
  const Icon = tool.icon;

  const [upload, setUpload] = useState<UploadInfo | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [listBusy, setListBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [previewFile, setPreviewFile] = useState<UploadedFile | null>(null);
  const [values, setValues] = useState<OptionValues>(() => defaultOptions(tool));
  const [customOptions, setCustomOptions] = useState<Record<string, unknown>>({});
  const [customReady, setCustomReady] = useState(false);
  const [job, setJob] = useState<Job | null>(null);
  const [starting, setStarting] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const uploadRef = useRef<UploadInfo | null>(null);
  const jobRef = useRef<Job | null>(null);
  const recordedJobRef = useRef<string | null>(null);
  const mountedRef = useRef(true);

  useEffect(() => { uploadRef.current = upload; }, [upload]);
  useEffect(() => { jobRef.current = job; }, [job]);

  useEffect(() => {
    const previousTitle = document.title;
    document.title = `${tool.name} — Pfile`;
    return () => { document.title = previousTitle; };
  }, [tool.name]);

  // Leaving the page discards the uploaded copy and cancels an active conversion.
  useEffect(() => {
    return () => {
      mountedRef.current = false;
      const currentUpload = uploadRef.current;
      if (currentUpload) void discardUpload(currentUpload.id);
      const currentJob = jobRef.current;
      if (currentJob && ACTIVE_STATES.has(currentJob.status)) void cancelJob(currentJob.id).catch(() => undefined);
    };
  }, []);

  const hasFiles = (upload?.files.length ?? 0) > 0;
  const files = upload?.files ?? [];
  const belowMin = hasFiles && files.length < tool.minFiles;
  const jobActive = Boolean(job && ACTIVE_STATES.has(job.status));
  const completed = job?.status === 'completed';

  // ── polling with real backend progress ───────────────────────────────────
  useEffect(() => {
    if (!job || !ACTIVE_STATES.has(job.status)) return undefined;
    let stopped = false;
    let timer = 0;
    const jobId = job.id;
    const poll = async () => {
      try {
        const next = await getJob(jobId);
        if (stopped) return;
        setJob(next);
        if (ACTIVE_STATES.has(next.status)) timer = window.setTimeout(poll, 450);
      } catch (err) {
        if (stopped) return;
        if (err instanceof ApiError && [404, 410].includes(err.status)) {
          setJob((previous) => (previous ? { ...previous, status: 'failed', stage: 'Failed', error: err.message, error_code: err.code } : previous));
        } else {
          setError(errorMessage(err));
          timer = window.setTimeout(poll, 1500);
        }
      }
    };
    timer = window.setTimeout(poll, 300);
    return () => { stopped = true; window.clearTimeout(timer); };
  }, [job?.id, job?.status]);

  // Record completed jobs in this session's history and recent tools.
  useEffect(() => {
    if (job?.status === 'completed' && recordedJobRef.current !== job.id) {
      recordedJobRef.current = job.id;
      addHistoryEntry(job, tool.name);
      addRecentTool(tool.id);
    }
  }, [job, tool.name, tool.id]);

  // ── uploads ──────────────────────────────────────────────────────────────
  const validateIncoming = (incoming: File[]): string | null => {
    const currentCount = upload?.files.length ?? 0;
    if (currentCount + incoming.length > tool.maxFiles) {
      return `${tool.name} accepts at most ${pluralize(tool.maxFiles, 'file')}. You already have ${currentCount}, so you can add ${Math.max(0, tool.maxFiles - currentCount)} more.`;
    }
    const allowed = new Set(tool.extensions);
    for (const file of incoming) {
      const ext = file.name.includes('.') ? file.name.split('.').pop()!.toLowerCase() : '';
      if (!ext || !allowed.has(ext)) {
        return `“${file.name}” is not supported by ${tool.name}. Supported types: ${extList(tool.extensions)}.`;
      }
      if (file.size === 0) return `“${file.name}” is empty. Choose a file with content.`;
      if (file.size > maxSizeMb * 1024 * 1024) {
        return `“${file.name}” is ${formatBytes(file.size)}. The limit is ${maxSizeMb} MB per file.`;
      }
      const declared = (catalog.health?.limits.max_files ?? 50);
      if (incoming.length > declared) return `You can upload at most ${declared} files at once.`;
    }
    if (incoming.length > tool.maxFiles) return `${tool.name} accepts at most ${pluralize(tool.maxFiles, 'file')}.`;
    return null;
  };

  const handleFiles = async (incoming: File[]) => {
    if (!incoming.length) return;
    const problem = validateIncoming(incoming);
    if (problem) { setError(problem); return; }
    setError(null);
    setFormError(null);
    setUploading(true);
    setUploadProgress(0);
    try {
      const result = upload ? await appendFiles(upload.id, incoming, setUploadProgress) : await uploadFiles(tool.id, incoming, setUploadProgress);
      if (!mountedRef.current) {
        // The user left while the request was running: do not leave an orphan upload on the server.
        void discardUpload(result.id);
        return;
      }
      setUpload(result);
      addRecentTool(tool.id);
    } catch (err) {
      setError(errorMessage(err));
      if (err instanceof ApiError && [404, 410].includes(err.status)) setUpload(null);
    } finally {
      setUploading(false);
      setUploadProgress(0);
    }
  };

  const handleRemove = async (file: UploadedFile) => {
    if (!upload) return;
    setListBusy(true);
    setError(null);
    try {
      const result = await removeUploadFile(upload.id, file.id);
      setUpload(result);
    } catch (err) {
      setError(errorMessage(err));
      if (err instanceof ApiError && [404, 410].includes(err.status)) setUpload(null);
    } finally {
      setListBusy(false);
    }
  };

  const handleMove = async (file: UploadedFile, direction: -1 | 1) => {
    if (!upload) return;
    const index = upload.files.findIndex((item) => item.id === file.id);
    const target = index + direction;
    if (index < 0 || target < 0 || target >= upload.files.length) return;
    const previous = upload;
    const reordered = [...upload.files];
    [reordered[index], reordered[target]] = [reordered[target], reordered[index]];
    setUpload({ ...upload, files: reordered });
    setListBusy(true);
    setError(null);
    try {
      const result = await reorderUpload(upload.id, reordered.map((item) => item.id));
      setUpload(result);
    } catch (err) {
      setError(errorMessage(err));
      if (err instanceof ApiError && [404, 410].includes(err.status)) setUpload(null);
      else setUpload(previous);
    } finally {
      setListBusy(false);
    }
  };

  // ── custom visual editors ────────────────────────────────────────────────
  const handleEditorChange = useCallback((options: { ops: Array<Omit<EditOp, 'id'>> }, ready: boolean) => {
    setCustomOptions(options as unknown as Record<string, unknown>);
    setCustomReady(ready);
  }, []);
  const handleSignerChange = useCallback((options: { signatures: Array<Omit<SignatureOp, 'id'>> }, ready: boolean) => {
    setCustomOptions(options as unknown as Record<string, unknown>);
    setCustomReady(ready);
  }, []);

  // ── settings helpers ─────────────────────────────────────────────────────
  const setFieldValue = (name: string, value: FieldValue) => {
    setValues((current) => ({ ...current, [name]: value }));
    setFormError(null);
  };

  const missingFields = useMemo(() => {
    if (tool.custom) return [];
    return tool.fields
      .filter((field) => {
        if (field.showIf && !field.showIf(values)) return false;
        if (!field.required) return false;
        const value = values[field.name];
        if (field.type === 'toggle') return !value;
        return value === '' || value === null || value === undefined;
      })
      .map((field) => field.label);
  }, [tool.fields, tool.custom, values]);

  const buildOptions = (): Record<string, unknown> => {
    if (tool.custom) return { ...customOptions };
    const options: Record<string, unknown> = {};
    for (const field of tool.fields) {
      if (field.showIf && !field.showIf(values)) continue;
      const raw = values[field.name];
      if (field.type === 'number') {
        if (raw === '' || raw === null || raw === undefined || Number.isNaN(Number(raw))) continue;
        options[field.name] = Number(raw);
      } else if (field.type === 'toggle') {
        options[field.name] = Boolean(raw);
      } else if (field.type === 'password') {
        if (raw !== '' && raw !== undefined) options[field.name] = String(raw);
      } else if (field.type === 'image') {
        if (raw) options[field.name] = raw;
      } else if (field.type === 'text' || field.type === 'textarea') {
        const text = String(raw ?? '').trim();
        if (tool.id === 'pdf-metadata' && text === '') continue;
        if (text !== '') options[field.name] = text;
      } else {
        options[field.name] = raw;
      }
    }
    return options;
  };

  // ── start / cancel / reset ───────────────────────────────────────────────
  const handleConvert = async () => {
    if (!upload || upload.files.length === 0) {
      setError('Upload at least one file before converting.');
      return;
    }
    if (upload.files.length < tool.minFiles) {
      setError(`${tool.name} needs at least ${pluralize(tool.minFiles, 'file')}. Add ${tool.minFiles - upload.files.length} more and try again.`);
      return;
    }
    if (unavailable) return;
    if (tool.custom && !customReady) {
      setFormError(tool.custom === 'sign' ? 'Draw and place at least one signature before applying.' : 'Add at least one edit on the page before applying.');
      return;
    }
    if (missingFields.length > 0) {
      setFormError(`Complete these settings first: ${missingFields.join(', ')}.`);
      return;
    }
    setFormError(null);
    setError(null);
    setStarting(true);
    try {
      const started = await createJob(upload.id, tool.id, buildOptions());
      recordedJobRef.current = null;
      setJob(started);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err) {
      setError(errorMessage(err));
      if (err instanceof ApiError && ['upload_unavailable', 'not_found'].includes(err.code)) setUpload(null);
    } finally {
      setStarting(false);
    }
  };

  const handleCancel = async () => {
    if (!job) return;
    setCancelling(true);
    try {
      const next = await cancelJob(job.id);
      setJob(next);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setCancelling(false);
    }
  };

  const resetWorkspace = () => {
    const currentJob = jobRef.current;
    if (currentJob && ACTIVE_STATES.has(currentJob.status)) void cancelJob(currentJob.id).catch(() => undefined);
    const currentUpload = uploadRef.current;
    if (currentUpload) void discardUpload(currentUpload.id);
    uploadRef.current = null;
    jobRef.current = null;
    recordedJobRef.current = null;
    setUpload(null);
    setJob(null);
    setValues(defaultOptions(tool));
    setCustomOptions({});
    setCustomReady(false);
    setError(null);
    setFormError(null);
    setUploading(false);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const backToSettings = () => {
    setJob(null);
    setFormError(null);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const canClickConvert = hasFiles && !uploading && !starting && !jobActive && !unavailable && !(belowMin);
  const showJobStage = Boolean(job);
  const hint = !hasFiles
    ? 'Upload a file to get started.'
    : belowMin
      ? `Add ${pluralize(tool.minFiles - files.length, 'more file')} — ${tool.name} needs at least ${tool.minFiles}.`
      : tool.custom && !customReady
        ? tool.custom === 'sign'
          ? 'Draw your signature and click the page to place it first.'
          : 'Add at least one edit on the page first.'
        : '';

  return (
    <main className="pb-6">
      <div className="section-pad pt-7 sm:pt-9">
        <nav className="flex items-center gap-1.5 text-xs font-semibold text-slate-500 dark:text-slate-400" aria-label="Breadcrumb">
          <Link to="/" className="rounded transition-colors hover:text-brand-600 dark:hover:text-brand-300">Home</Link>
          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          <Link to="/#tools" className="rounded transition-colors hover:text-brand-600 dark:hover:text-brand-300">All tools</Link>
          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          <span className="text-slate-800 dark:text-slate-200" aria-current="page">{tool.name}</span>
        </nav>

        <header className="mt-5 flex flex-col gap-5 border-b border-slate-200/80 pb-7 sm:flex-row sm:items-start dark:border-white/[0.08]">
          <span className={classNames('inline-flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl sm:h-[72px] sm:w-[72px]', accent.tile)}>
            <Icon className="h-8 w-8" strokeWidth={1.8} aria-hidden="true" />
          </span>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-3xl font-extrabold tracking-[-0.035em] text-slate-900 sm:text-4xl dark:text-white">{tool.name}</h1>
              {tool.custom === 'editor' && <span className="chip">Visual editor</span>}
              {catalog.status === 'ready' && serverTool?.available && <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-bold text-emerald-700 dark:bg-emerald-400/10 dark:text-emerald-300">Engine ready</span>}
            </div>
            <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-600 sm:text-[15px] dark:text-slate-300">{tool.description}</p>
            <div className="mt-3.5 flex flex-wrap gap-2 text-[11px]">
              <span className="chip"><Lock className="h-3 w-3" aria-hidden="true" /> {extList(tool.extensions)}</span>
              <span className="chip">{tool.minFiles === tool.maxFiles ? pluralize(tool.maxFiles, 'file') : `${tool.minFiles}–${tool.maxFiles} files`}</span>
              <span className="chip">Up to {maxSizeMb} MB each</span>
              {serverTool?.output_hint && <span className="chip"><Sparkles className="h-3 w-3" aria-hidden="true" /> {serverTool.output_hint}</span>}
            </div>
          </div>
        </header>

        {unavailable && (
          <div className="mt-6 flex items-start gap-3 rounded-2xl border border-amber-300/80 bg-amber-50 px-4 py-4 text-sm text-amber-950 dark:border-amber-400/25 dark:bg-amber-400/[0.08] dark:text-amber-100" role="alert">
            <ServerCrash className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-bold">This tool needs an engine that is not installed on this server.</p>
              <p className="mt-1 text-amber-900/85 dark:text-amber-100/80">{unavailableReason}. Install it, restart Pfile, then reload this page. Other tools continue to work.</p>
            </div>
          </div>
        )}

        {catalog.status === 'error' && (
          <div className="mt-6 flex flex-col items-start justify-between gap-3 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-4 text-sm text-rose-800 sm:flex-row sm:items-center dark:border-rose-400/20 dark:bg-rose-500/10 dark:text-rose-200" role="alert">
            <div className="flex items-start gap-3">
              <ServerCrash className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              <div>
                <p className="font-bold">Pfile cannot reach its server</p>
                <p className="mt-0.5 text-rose-700/90 dark:text-rose-200/85">{catalog.error || 'The API did not answer.'} Start the backend, then try again.</p>
              </div>
            </div>
            <button type="button" onClick={catalog.refresh} className="btn-secondary shrink-0 !py-2">
              <RefreshCw className="h-4 w-4" aria-hidden="true" /> Retry connection
            </button>
          </div>
        )}

        {error && (
          <div className="mt-6 flex items-start justify-between gap-3 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3.5 text-sm font-medium text-rose-800 dark:border-rose-400/20 dark:bg-rose-500/10 dark:text-rose-200" role="alert">
            <span className="flex items-start gap-2.5"><AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" /> {error}</span>
            <button type="button" onClick={() => setError(null)} className="rounded-lg p-1 text-rose-500 hover:bg-rose-100 focus-visible:ring-2 focus-visible:ring-rose-500 dark:hover:bg-rose-500/20" aria-label="Dismiss error">
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        )}

        {showJobStage && job ? (
          <div className="mx-auto mt-8 max-w-4xl space-y-5">
            {jobActive && <ProgressPanel job={job} cancelling={cancelling} onCancel={handleCancel} />}

            {completed && (
              <ResultPanel
                job={job}
                ttlMinutes={ttlMinutes}
                onConvertAnother={resetWorkspace}
                onChangeSettings={backToSettings}
                onGoHistory={() => navigate('/history')}
              />
            )}

            {(job.status === 'failed' || job.status === 'cancelled') && (
              <section className="pfile-card border-rose-200/80 p-6 sm:p-8 dark:border-rose-400/20" role="alert">
                <div className="flex flex-col gap-5 sm:flex-row sm:items-start">
                  <span className={classNames('inline-flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl', job.status === 'cancelled' ? 'bg-slate-100 text-slate-600 dark:bg-white/[0.07] dark:text-slate-300' : 'bg-rose-50 text-rose-600 dark:bg-rose-500/10 dark:text-rose-300')}>
                    {job.status === 'cancelled' ? <RotateCcw className="h-6 w-6" aria-hidden="true" /> : <AlertCircle className="h-6 w-6" aria-hidden="true" />}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-rose-600 dark:text-rose-300">{job.status === 'cancelled' ? 'Stopped' : 'Conversion failed'}</p>
                    <h2 className="mt-1 text-2xl font-extrabold tracking-[-0.03em] text-slate-900 dark:text-white">
                      {job.status === 'cancelled' ? 'Conversion cancelled' : 'Pfile could not finish this conversion'}
                    </h2>
                    <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-slate-600 dark:text-slate-300">
                      {job.status === 'cancelled' ? 'The worker was stopped. No output files were kept. Your uploaded files are still ready if you want to try again.' : job.error || 'The conversion failed for an unknown reason.'}
                    </p>
                    {job.error_code && job.status === 'failed' && (
                      <p className="mt-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-400">Reason code: {job.error_code}</p>
                    )}
                    <div className="mt-5 flex flex-wrap gap-3">
                      <button type="button" onClick={handleConvert} disabled={starting || uploading || belowMin} className="btn-primary">
                        {starting ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <RefreshCw className="h-4 w-4" aria-hidden="true" />}
                        {job.status === 'cancelled' ? 'Start again' : 'Try again'}
                      </button>
                      <button type="button" onClick={backToSettings} className="btn-secondary">
                        <Settings2 className="h-4 w-4" aria-hidden="true" /> Back to settings
                      </button>
                      <button type="button" onClick={resetWorkspace} className="btn-ghost">
                        <RotateCcw className="h-4 w-4" aria-hidden="true" /> Start over with new files
                      </button>
                    </div>
                  </div>
                </div>
              </section>
            )}
          </div>
        ) : (
          <div className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px] xl:gap-8">
            {/* ── Left: files, previews and visual editors ─────────────── */}
            <div className="min-w-0 space-y-4">
              {!hasFiles ? (
                <UploadZone
                  accept={tool.extensions.map((ext) => `.${ext}`).join(',')}
                  multiple={tool.maxFiles > 1}
                  onFiles={handleFiles}
                  disabled={unavailable}
                  uploading={uploading}
                  progress={uploadProgress}
                  maxSizeMb={maxSizeMb}
                  supportedLabel={`Accepts ${extList(tool.extensions)}`}
                  maxFilesHint={tool.maxFiles === 1 ? 'One file' : `Up to ${tool.maxFiles} files`}
                />
              ) : (
                <>
                  {tool.custom ? (
                    <div className="pfile-panel p-4 sm:p-5">
                      {tool.custom === 'editor' ? (
                        <PdfEditor key={files[0].id} file={files[0]} disabled={jobActive} onChange={handleEditorChange} />
                      ) : (
                        <PdfSigner key={files[0].id} file={files[0]} disabled={jobActive} onChange={handleSignerChange} />
                      )}
                    </div>
                  ) : (
                    <section className="space-y-3" aria-label="Selected files">
                      <div className="flex items-center justify-between gap-3">
                        <h2 className="text-sm font-bold text-slate-900 dark:text-white">
                          Selected files <span className="ml-1 font-medium text-slate-400">({files.length})</span>
                        </h2>
                        {files.length > 1 && <span className="inline-flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400"><Info className="h-3.5 w-3.5" aria-hidden="true" /> Use arrows to set the order</span>}
                      </div>
                      <FileList files={files} busy={listBusy} onRemove={handleRemove} onMove={handleMove} onPreview={setPreviewFile} />
                    </section>
                  )}
                  <UploadZone
                    accept={tool.extensions.map((ext) => `.${ext}`).join(',')}
                    multiple={tool.maxFiles > 1}
                    onFiles={handleFiles}
                    disabled={unavailable || uploading}
                    uploading={uploading}
                    progress={uploadProgress}
                    maxSizeMb={maxSizeMb}
                    supportedLabel={`Accepts ${extList(tool.extensions)}`}
                    compact
                  />
                </>
              )}

              {tool.id === 'compare-pdf' && hasFiles && (
                <div className="flex items-start gap-2.5 rounded-2xl border border-sky-200/80 bg-sky-50/70 px-4 py-3 text-xs leading-relaxed text-sky-900 dark:border-sky-400/20 dark:bg-sky-400/[0.07] dark:text-sky-100">
                  <Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <span><strong>File 1 is the original and File 2 is the revised version.</strong> Use the arrows to swap them if needed. The report shows Original, Revised and Differences side by side for every page.</span>
                </div>
              )}

              {tool.id === 'unlock-pdf' && hasFiles && (
                <div className="flex items-start gap-2.5 rounded-2xl border border-amber-200/80 bg-amber-50/70 px-4 py-3 text-xs leading-relaxed text-amber-950 dark:border-amber-400/20 dark:bg-amber-400/[0.07] dark:text-amber-100">
                  <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>Only unlock documents you own or have permission to modify. Pfile asks you to confirm this before removing a password.</span>
                </div>
              )}
            </div>

            {/* ── Right: settings and convert ───────────────────────────── */}
            <aside className="lg:sticky lg:top-24 lg:self-start">
              <div className="pfile-card p-5 sm:p-6">
                <div className="flex items-center gap-2.5">
                  <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-500/10 dark:text-brand-300">
                    <Settings2 className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <h2 className="text-base font-bold tracking-[-0.015em] text-slate-900 dark:text-white">
                    {tool.custom ? 'Finish and convert' : 'Conversion settings'}
                  </h2>
                </div>

                <div className="mt-5 space-y-4">
                  {tool.custom ? (
                    <p className="rounded-xl border border-slate-200/80 bg-slate-50/70 px-3.5 py-3 text-xs leading-relaxed text-slate-600 dark:border-white/[0.08] dark:bg-white/[0.025] dark:text-slate-300">
                      {tool.custom === 'editor'
                        ? 'Use the tools on the left to add text, shapes, highlights or images. Select any object on the page or in the list to adjust it. Your edits are applied as a new layer over the original pages.'
                        : 'Draw your signature on the left, press “Use this signature”, then click the page to place it. You can place the same signature on several pages.'}
                    </p>
                  ) : tool.fields.length > 0 ? (
                    tool.fields.filter((field) => !field.showIf || field.showIf(values)).map((field) => (
                      <DynamicField key={field.name} field={field} value={values[field.name]} onChange={setFieldValue} disabled={unavailable || uploading} />
                    ))
                  ) : (
                    <p className="rounded-xl border border-slate-200/80 bg-slate-50/70 px-3.5 py-3 text-xs leading-relaxed text-slate-600 dark:border-white/[0.08] dark:bg-white/[0.025] dark:text-slate-300">
                      No settings needed — this tool uses careful defaults for quality and layout.
                    </p>
                  )}
                </div>

                {formError && (
                  <p className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-semibold leading-relaxed text-rose-700 dark:border-rose-400/20 dark:bg-rose-500/10 dark:text-rose-200" role="alert">
                    {formError}
                  </p>
                )}

                <button
                  type="button"
                  onClick={handleConvert}
                  disabled={!canClickConvert}
                  className="btn-primary mt-5 w-full !py-3.5 !text-[15px]"
                  aria-describedby={hint ? 'convert-hint' : undefined}
                >
                  {starting ? <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" /> : <Sparkles className="h-5 w-5" aria-hidden="true" />}
                  {starting ? 'Starting worker…' : upload ? `${tool.actionLabel} (${files.length})` : tool.actionLabel}
                </button>
                {hint && (
                  <p id="convert-hint" className="mt-2.5 text-center text-xs leading-relaxed text-slate-500 dark:text-slate-400">{hint}</p>
                )}
                <p className="mt-2.5 text-center text-[11px] text-slate-400 dark:text-slate-500">No watermark added · Files deleted automatically</p>
              </div>

              <div className="mt-4 rounded-2xl border border-slate-200/80 bg-white/60 p-4 dark:border-white/[0.08] dark:bg-white/[0.02]">
                <ul className="space-y-2.5 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                  <li className="flex items-start gap-2.5"><ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" aria-hidden="true" /><span>Files are checked by signature, stored under random names and removed after the job expires in {ttlMinutes} minutes.</span></li>
                  <li className="flex items-start gap-2.5"><Lock className="mt-0.5 h-4 w-4 shrink-0 text-brand-500" aria-hidden="true" /><span>Every conversion runs in its own isolated worker process with a hard timeout.</span></li>
                  <li className="flex items-start gap-2.5"><Clock3 className="mt-0.5 h-4 w-4 shrink-0 text-violet-500" aria-hidden="true" /><span>History stays in this browser session. Nothing is uploaded to a third party.</span></li>
                </ul>
              </div>
            </aside>
          </div>
        )}
      </div>

      <PreviewModal file={previewFile} onClose={() => setPreviewFile(null)} />
    </main>
  );
}
