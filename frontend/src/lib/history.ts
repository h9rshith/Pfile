import type { Job, JobOutput, JobWarning } from './api';

export interface HistoryEntry {
  jobId: string;
  toolId: string;
  toolName: string;
  files: string[];
  outputs: Array<Pick<JobOutput, 'name' | 'size' | 'download_url' | 'description'>>;
  zipUrl: string | null;
  warnings: JobWarning[];
  finishedAt: number;
  durationSeconds: number | null;
}

const HISTORY_KEY = 'pfile_history_session_v1';
const RECENT_KEY = 'pfile_recent_tools_v1';
const MAX_HISTORY = 30;
const MAX_RECENT = 6;

function safeParse<T>(raw: string | null, fallback: T): T {
  if (!raw) return fallback;
  try {
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

export function getHistory(): HistoryEntry[] {
  try {
    const list = safeParse<HistoryEntry[]>(sessionStorage.getItem(HISTORY_KEY), []);
    return Array.isArray(list) ? list : [];
  } catch {
    return [];
  }
}

export function addHistoryEntry(job: Job, toolName: string): HistoryEntry {
  const entry: HistoryEntry = {
    jobId: job.id,
    toolId: job.tool,
    toolName,
    files: job.inputs.map((item) => item.name),
    outputs: job.outputs.map((item) => ({
      name: item.name,
      size: item.size,
      download_url: item.download_url,
      description: item.description,
    })),
    zipUrl: job.zip_url,
    warnings: job.warnings,
    finishedAt: job.finished_at || Date.now() / 1000,
    durationSeconds: job.duration_seconds,
  };
  try {
    const current = getHistory().filter((item) => item.jobId !== entry.jobId);
    sessionStorage.setItem(HISTORY_KEY, JSON.stringify([entry, ...current].slice(0, MAX_HISTORY)));
  } catch {
    // Session storage can be disabled; history is a convenience, not a requirement.
  }
  return entry;
}

export function clearHistory(): void {
  try {
    sessionStorage.removeItem(HISTORY_KEY);
  } catch {
    // ignore
  }
}

export function getRecentTools(): string[] {
  try {
    const list = safeParse<string[]>(localStorage.getItem(RECENT_KEY), []);
    return Array.isArray(list) ? list.filter((item) => typeof item === 'string').slice(0, MAX_RECENT) : [];
  } catch {
    return [];
  }
}

export function addRecentTool(toolId: string): void {
  try {
    const current = getRecentTools().filter((id) => id !== toolId);
    localStorage.setItem(RECENT_KEY, JSON.stringify([toolId, ...current].slice(0, MAX_RECENT)));
  } catch {
    // ignore
  }
}
