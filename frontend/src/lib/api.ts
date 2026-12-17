export type FileKind = 'pdf' | 'word' | 'slides' | 'sheets' | 'image' | 'text' | 'html';

export interface UploadedFile {
  id: string;
  name: string;
  size: number;
  ext: string;
  kind: FileKind;
  mime: string;
  page_count: number | null;
  page_sizes: number[][];
  first_page_size: [number | null, number | null] | number[];
  encrypted: boolean;
  previews: string[];
}

export interface UploadInfo {
  id: string;
  tool: string;
  files: UploadedFile[];
  created_at: number;
}

export interface JobOutput {
  id: string;
  name: string;
  size: number;
  mime: string;
  description: string;
  download_url: string;
}

export interface JobWarning {
  code: string;
  message: string;
  severity: 'info' | 'warning' | 'error' | string;
}

export type JobStatus = 'queued' | 'processing' | 'completed' | 'failed' | 'cancelled';

export interface Job {
  id: string;
  tool: string;
  status: JobStatus;
  progress: number;
  stage: string;
  created_at: number;
  started_at: number | null;
  finished_at: number | null;
  duration_seconds: number | null;
  error: string | null;
  error_code: string | null;
  warnings: JobWarning[];
  summary: Record<string, unknown>;
  inputs: Array<{ name: string; size: number; ext: string }>;
  outputs: JobOutput[];
  zip_url: string | null;
}

export interface EngineInfo {
  label: string;
  available: boolean;
  path: string | null;
  version: string;
  needed_for: string;
  languages?: string[];
}

export interface HealthInfo {
  status: string;
  name: string;
  version: string;
  engines: Record<string, EngineInfo>;
  limits: {
    max_file_size_mb: number;
    max_files: number;
    upload_ttl_minutes: number;
    job_ttl_minutes: number;
    max_options_mb: number;
  };
  ocr_languages: string[];
}

export interface ServerTool {
  id: string;
  name: string;
  category: string;
  extensions: string[];
  min_files: number;
  max_files: number;
  requires: string[];
  timeout: number;
  popular: boolean;
  output_hint: string;
  notes: string[];
  available: boolean;
  unavailable_reason: string;
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined || '').replace(/\/$/, '');

export function apiUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) return path;
  return `${API_BASE}${path}`;
}

export class ApiError extends Error {
  code: string;
  status: number;
  details?: unknown;

  constructor(message: string, code = 'request_failed', status = 0, details?: unknown) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
      ...init,
      headers: {
        ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
        ...(init?.headers || {}),
      },
    });
  } catch {
    throw new ApiError('Pfile cannot reach its server. Check that the backend is running and try again.', 'network_error', 0);
  }
  if (response.status === 204) return undefined as T;
  let payload: unknown = null;
  const text = await response.text();
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = null;
    }
  }
  if (!response.ok) {
    const error = (payload as { error?: { message?: string; code?: string; details?: unknown } } | null)?.error;
    let message = error?.message || `The server answered with an error (${response.status}).`;
    if (response.status === 429) message = 'Too many requests in a short time. Wait a moment and try again.';
    throw new ApiError(message, error?.code || 'http_error', response.status, error?.details);
  }
  return payload as T;
}

export function getHealth(): Promise<HealthInfo> {
  return request<HealthInfo>('/api/health');
}

export function getServerTools(): Promise<{ tools: ServerTool[]; count: number }> {
  return request('/api/tools');
}

function uploadWithProgress(url: string, formData: FormData, onProgress?: (percent: number) => void): Promise<UploadInfo> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', apiUrl(url));
    xhr.responseType = 'text';
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.min(99, Math.round((event.loaded / event.total) * 100)));
      }
    };
    xhr.onerror = () => reject(new ApiError('The upload was interrupted. Check your connection and try again.', 'network_error', 0));
    xhr.onabort = () => reject(new ApiError('The upload was cancelled.', 'upload_cancelled', 0));
    xhr.onload = () => {
      let payload: unknown = null;
      try {
        payload = JSON.parse(xhr.responseText);
      } catch {
        payload = null;
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        onProgress?.(100);
        resolve(payload as UploadInfo);
      } else {
        const error = (payload as { error?: { message?: string; code?: string; details?: unknown } } | null)?.error;
        let message = error?.message || `The upload failed (${xhr.status}).`;
        if (xhr.status === 429) message = 'Too many uploads in a short time. Wait a moment and try again.';
        reject(new ApiError(message, error?.code || 'upload_failed', xhr.status, error?.details));
      }
    };
    xhr.send(formData);
  });
}

export function uploadFiles(tool: string, files: File[], onProgress?: (percent: number) => void): Promise<UploadInfo> {
  const form = new FormData();
  form.append('tool', tool);
  files.forEach((file) => form.append('files', file, file.name));
  return uploadWithProgress('/api/uploads', form, onProgress);
}

export function appendFiles(uploadId: string, files: File[], onProgress?: (percent: number) => void): Promise<UploadInfo> {
  const form = new FormData();
  files.forEach((file) => form.append('files', file, file.name));
  return uploadWithProgress(`/api/uploads/${uploadId}/files`, form, onProgress);
}

export function removeUploadFile(uploadId: string, fileId: string): Promise<UploadInfo> {
  return request<UploadInfo>(`/api/uploads/${uploadId}/files/${fileId}`, { method: 'DELETE' });
}

export function reorderUpload(uploadId: string, fileIds: string[]): Promise<UploadInfo> {
  return request<UploadInfo>(`/api/uploads/${uploadId}/order`, {
    method: 'PATCH',
    body: JSON.stringify({ file_ids: fileIds }),
  });
}

export function discardUpload(uploadId: string): Promise<void> {
  return request<void>(`/api/uploads/${uploadId}`, { method: 'DELETE' }).catch(() => undefined);
}

export function createJob(uploadId: string, tool: string, options: Record<string, unknown>): Promise<Job> {
  return request<Job>('/api/jobs', {
    method: 'POST',
    body: JSON.stringify({ upload_id: uploadId, tool, options }),
  });
}

export function getJob(jobId: string): Promise<Job> {
  return request<Job>(`/api/jobs/${jobId}`);
}

export function cancelJob(jobId: string): Promise<Job> {
  return request<Job>(`/api/jobs/${jobId}/cancel`, { method: 'POST' });
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return 'Something went wrong. Try again.';
}
