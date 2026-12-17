import { Loader2, ShieldCheck, X } from 'lucide-react';
import type { Job } from '../lib/api';
import { formatBytes } from '../lib/utils';

interface ProgressPanelProps {
  job: Job;
  cancelling: boolean;
  onCancel: () => void;
}

export function ProgressPanel({ job, cancelling, onCancel }: ProgressPanelProps) {
  const queued = job.status === 'queued';
  const cancellingNow = job.stage === 'Cancelling' || cancelling || job.status === 'cancelled';
  return (
    <section className="pfile-panel overflow-hidden p-5 sm:p-6" aria-live="polite" aria-label="Conversion progress">
      <div className="flex items-start gap-4">
        <span className="relative inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-brand-50 text-brand-600 dark:bg-brand-500/10 dark:text-brand-300">
          {queued ? <span className="absolute inset-0 rounded-2xl border border-brand-400/50 animate-pulse-ring" aria-hidden="true" /> : null}
          <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-bold uppercase tracking-[0.15em] text-brand-600 dark:text-brand-300">
            {queued ? 'Queued' : 'Converting'}
          </p>
          <h2 className="mt-1 text-lg font-bold tracking-[-0.02em] text-slate-900 dark:text-white">
            {queued ? 'Waiting for a free worker' : 'Your document is being processed'}
          </h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">{job.stage || (queued ? 'Another job is finishing first.' : 'Working…')}</p>
        </div>
        {!cancellingNow ? (
          <button type="button" onClick={onCancel} className="btn-ghost shrink-0" aria-label="Cancel conversion">
            <X className="h-4 w-4" aria-hidden="true" /> <span className="hidden sm:inline">Cancel</span>
          </button>
        ) : null}
      </div>

      <div className="mt-5">
        {queued && job.progress === 0 ? (
          <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-white/[0.06]">
            <div className="shimmer h-full w-full rounded-full" />
          </div>
        ) : (
          <>
            <div className="mb-2 flex items-center justify-between text-xs font-semibold">
              <span className="text-slate-500 dark:text-slate-400">{cancellingNow ? 'Stopping the worker…' : 'Real progress from the conversion worker'}</span>
              <span className="tabular-nums text-brand-700 dark:text-brand-300">{cancellingNow ? '—' : `${job.progress}%`}</span>
            </div>
            <div
              className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-white/[0.07]"
              role="progressbar"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={job.progress}
              aria-label="Conversion progress"
            >
              <div className="progress-stripes h-full rounded-full bg-gradient-to-r from-brand-600 to-brand-500 transition-[width] duration-500 ease-out" style={{ width: `${Math.max(2, job.progress)}%` }} />
            </div>
          </>
        )}
      </div>

      <div className="mt-5 flex flex-wrap items-center gap-x-4 gap-y-1.5 border-t border-slate-200/70 pt-4 text-xs text-slate-500 dark:border-white/[0.07] dark:text-slate-400">
        <span className="inline-flex items-center gap-1.5">
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-500" aria-hidden="true" />
          Private job workspace
        </span>
        <span>{job.inputs.map((file) => `${file.name} (${formatBytes(file.size)})`).join(' · ')}</span>
      </div>
    </section>
  );
}
