import { useCallback, useRef, useState, type DragEvent, type KeyboardEvent } from 'react';
import { CloudUpload, FilePlus2, Loader2 } from 'lucide-react';
import { classNames, formatBytes } from '../lib/utils';

interface UploadZoneProps {
  accept: string;
  multiple: boolean;
  onFiles: (files: File[]) => void;
  disabled?: boolean;
  uploading?: boolean;
  progress?: number;
  maxSizeMb: number;
  supportedLabel: string;
  compact?: boolean;
  maxFilesHint?: string;
}

export function UploadZone({
  accept,
  multiple,
  onFiles,
  disabled = false,
  uploading = false,
  progress = 0,
  maxSizeMb,
  supportedLabel,
  compact = false,
  maxFilesHint,
}: UploadZoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragActive, setDragActive] = useState(false);
  const dragDepth = useRef(0);
  const blocked = disabled || uploading;

  const openPicker = useCallback(() => {
    if (blocked) return;
    inputRef.current?.click();
  }, [blocked]);

  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      openPicker();
    }
  };

  const handleDragEnter = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    if (blocked) return;
    dragDepth.current += 1;
    setDragActive(true);
  };

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    dragDepth.current = Math.max(0, dragDepth.current - 1);
    if (dragDepth.current === 0) setDragActive(false);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    dragDepth.current = 0;
    setDragActive(false);
    if (blocked) return;
    const files = Array.from(event.dataTransfer.files || []);
    if (files.length) onFiles(files);
  };

  const input = (
    <input
      ref={inputRef}
      type="file"
      accept={accept}
      multiple={multiple}
      className="sr-only"
      tabIndex={-1}
      onChange={(event) => {
        const files = Array.from(event.target.files || []);
        if (files.length) onFiles(files);
        event.target.value = '';
      }}
      aria-hidden="true"
    />
  );

  if (compact) {
    return (
      <>
        {input}
        <div
          role="button"
          tabIndex={blocked ? -1 : 0}
          aria-label="Add more files"
          aria-disabled={blocked}
          onClick={openPicker}
          onKeyDown={handleKeyDown}
          onDragEnter={handleDragEnter}
          onDragOver={(event) => event.preventDefault()}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          className={classNames(
            'flex cursor-pointer items-center justify-center gap-2.5 rounded-2xl border border-dashed px-4 py-3.5 text-sm font-semibold transition-all duration-200 focus-visible:ring-2 focus-visible:ring-brand-500',
            dragActive
              ? 'border-brand-500 bg-brand-50 text-brand-700 dark:bg-brand-500/10 dark:text-brand-200'
              : 'border-slate-300 text-slate-600 hover:border-brand-400 hover:bg-brand-50/60 hover:text-brand-700 dark:border-white/15 dark:text-slate-300 dark:hover:border-brand-400/50 dark:hover:bg-brand-500/[0.07] dark:hover:text-brand-200',
            blocked && 'pointer-events-none opacity-50',
          )}
        >
          {uploading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <FilePlus2 className="h-4 w-4" aria-hidden="true" />}
          {uploading ? `Uploading ${progress}%` : 'Add more files — drop them here or browse'}
        </div>
      </>
    );
  }

  return (
    <div
      role="button"
      tabIndex={blocked ? -1 : 0}
      aria-label="Upload files: drop them here or press Enter to browse"
      aria-disabled={blocked}
      onClick={openPicker}
      onKeyDown={handleKeyDown}
      onDragEnter={handleDragEnter}
      onDragOver={(event) => event.preventDefault()}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
      className={classNames(
        'group relative flex cursor-pointer flex-col items-center justify-center overflow-hidden rounded-3xl border-2 border-dashed px-6 py-10 text-center transition-all duration-300 focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-2 focus-visible:ring-offset-white sm:py-12 dark:focus-visible:ring-offset-[#0D1628]',
        dragActive
          ? 'scale-[1.01] border-brand-500 bg-brand-50 dark:bg-brand-500/10'
          : 'border-slate-300/90 bg-slate-50/60 hover:border-brand-400 hover:bg-brand-50/50 dark:border-white/15 dark:bg-white/[0.025] dark:hover:border-brand-400/50 dark:hover:bg-brand-500/[0.06]',
        blocked && 'pointer-events-none opacity-60',
      )}
    >
      {input}
      <div
        className={classNames(
          'absolute inset-x-0 top-0 h-24 bg-gradient-to-b from-brand-500/[0.08] to-transparent transition-opacity duration-300',
          dragActive ? 'opacity-100' : 'opacity-0 group-hover:opacity-100',
        )}
        aria-hidden="true"
      />
      {uploading ? (
        <div className="relative w-full max-w-xs">
          <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-brand-50 text-brand-600 dark:bg-brand-500/10 dark:text-brand-300">
            <Loader2 className="h-7 w-7 animate-spin" aria-hidden="true" />
          </div>
          <p className="mt-4 text-base font-bold text-slate-900 dark:text-white">Uploading securely…</p>
          <div className="mt-4 h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-white/10" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress} aria-label="Upload progress">
            <div className="progress-stripes h-full rounded-full bg-brand-600 transition-[width] duration-200" style={{ width: `${Math.max(4, progress)}%` }} />
          </div>
          <p className="mt-2 text-xs font-semibold text-slate-500 dark:text-slate-400">{progress}% sent to Pfile</p>
        </div>
      ) : (
        <>
          <div className="relative flex h-16 w-16 items-center justify-center rounded-2xl bg-white text-brand-600 shadow-soft ring-1 ring-slate-200/80 transition-transform duration-300 group-hover:-translate-y-1 dark:bg-white/[0.06] dark:text-brand-300 dark:ring-white/10">
            <CloudUpload className="h-7 w-7" aria-hidden="true" />
          </div>
          <p className="relative mt-5 text-lg font-bold tracking-[-0.02em] text-slate-900 dark:text-white">
            {dragActive ? 'Release to upload' : 'Drop your files here'}
          </p>
          <p className="relative mt-1.5 text-sm text-slate-500 dark:text-slate-400">
            or <span className="font-semibold text-brand-600 underline decoration-brand-300 underline-offset-4 dark:text-brand-300">browse from your device</span>
          </p>
          <p className="relative mt-4 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
            {supportedLabel} {maxFilesHint ? `· ${maxFilesHint}` : ''} · up to {formatBytes(maxSizeMb * 1024 * 1024)} each
          </p>
          <p className="relative mt-1 text-[11px] text-slate-400 dark:text-slate-500">Private by default · files are deleted automatically</p>
        </>
      )}
    </div>
  );
}
