import { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, X } from 'lucide-react';
import type { UploadedFile } from '../lib/api';
import { apiUrl } from '../lib/api';
import { classNames, withPreviewWidth } from '../lib/utils';

interface PreviewModalProps {
  file: UploadedFile | null;
  onClose: () => void;
}

export function PreviewModal({ file, onClose }: PreviewModalProps) {
  const [pageIndex, setPageIndex] = useState(0);
  const pageCount = file?.previews.length || 0;

  useEffect(() => {
    setPageIndex(0);
  }, [file?.id]);

  useEffect(() => {
    if (!file) return undefined;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
      if (event.key === 'ArrowLeft') setPageIndex((value) => Math.max(0, value - 1));
      if (event.key === 'ArrowRight') setPageIndex((value) => Math.min(pageCount - 1, value + 1));
    };
    window.addEventListener('keydown', onKey);
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      window.removeEventListener('keydown', onKey);
      document.body.style.overflow = previous;
    };
  }, [file, pageCount, onClose]);

  if (!file) return null;
  const isPdf = file.kind === 'pdf';
  const currentUrl = file.previews[Math.min(pageIndex, pageCount - 1)];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-3 backdrop-blur-sm sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-label={`Preview of ${file.name}`}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="flex max-h-[94vh] w-full max-w-5xl flex-col overflow-hidden rounded-3xl border border-white/10 bg-white shadow-2xl dark:bg-[#0D1628]">
        <div className="flex items-center justify-between gap-4 border-b border-slate-200/80 px-4 py-3.5 sm:px-6 dark:border-white/[0.08]">
          <div className="min-w-0">
            <p className="truncate text-sm font-bold text-slate-900 dark:text-white">{file.name}</p>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              {isPdf ? `Page ${Math.min(pageIndex + 1, pageCount)} of ${pageCount} · file preview before conversion` : 'Image preview · file preview before conversion'}
            </p>
          </div>
          <button
            type="button"
            autoFocus
            onClick={onClose}
            className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 focus-visible:ring-2 focus-visible:ring-brand-500 dark:text-slate-300 dark:hover:bg-white/10 dark:hover:text-white"
            aria-label="Close preview"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        <div className="relative flex min-h-0 flex-1 items-center justify-center overflow-auto bg-slate-100 p-4 sm:p-6 dark:bg-[#070D1B]">
          {isPdf && pageCount > 1 && (
            <button
              type="button"
              onClick={() => setPageIndex((value) => Math.max(0, value - 1))}
              disabled={pageIndex === 0}
              className="absolute left-3 top-1/2 z-10 inline-flex h-11 w-11 -translate-y-1/2 items-center justify-center rounded-full border border-slate-200 bg-white/95 text-slate-700 shadow-soft transition hover:bg-brand-600 hover:text-white disabled:opacity-30 disabled:hover:bg-white disabled:hover:text-slate-700 dark:border-white/10 dark:bg-[#0D1628]/95 dark:text-slate-200"
              aria-label="Previous page"
            >
              <ChevronLeft className="h-5 w-5" aria-hidden="true" />
            </button>
          )}
          {currentUrl ? (
            <img
              key={currentUrl}
              src={apiUrl(withPreviewWidth(currentUrl, 1100))}
              alt={`${file.name} preview page ${pageIndex + 1}`}
              className={classNames('mx-auto h-auto w-auto max-w-full rounded-lg object-contain shadow-soft', isPdf ? 'max-h-[68vh]' : 'max-h-[72vh]')}
            />
          ) : (
            <p className="p-10 text-sm text-slate-500">Preview is not available for this file.</p>
          )}
          {isPdf && pageCount > 1 && (
            <button
              type="button"
              onClick={() => setPageIndex((value) => Math.min(pageCount - 1, value + 1))}
              disabled={pageIndex >= pageCount - 1}
              className="absolute right-3 top-1/2 z-10 inline-flex h-11 w-11 -translate-y-1/2 items-center justify-center rounded-full border border-slate-200 bg-white/95 text-slate-700 shadow-soft transition hover:bg-brand-600 hover:text-white disabled:opacity-30 disabled:hover:bg-white disabled:hover:text-slate-700 dark:border-white/10 dark:bg-[#0D1628]/95 dark:text-slate-200"
              aria-label="Next page"
            >
              <ChevronRight className="h-5 w-5" aria-hidden="true" />
            </button>
          )}
        </div>

        {isPdf && pageCount > 1 && (
          <div className="no-scrollbar flex gap-2 overflow-x-auto border-t border-slate-200/80 bg-white px-4 py-3 sm:px-6 dark:border-white/[0.08] dark:bg-[#0D1628]">
            {file.previews.map((url, index) => (
              <button
                key={url}
                type="button"
                onClick={() => setPageIndex(index)}
                className={classNames(
                  'relative h-20 w-16 shrink-0 overflow-hidden rounded-lg border-2 bg-slate-100 transition-all focus-visible:ring-2 focus-visible:ring-brand-500 dark:bg-white/[0.05]',
                  index === pageIndex ? 'border-brand-500 ring-2 ring-brand-500/20' : 'border-transparent opacity-70 hover:opacity-100',
                )}
                aria-label={`Go to page ${index + 1}`}
                aria-current={index === pageIndex ? 'page' : undefined}
              >
                <img src={apiUrl(withPreviewWidth(url, 180))} alt="" loading="lazy" className="h-full w-full object-cover" />
                <span className="absolute bottom-0.5 right-0.5 rounded bg-slate-900/80 px-1 text-[9px] font-bold text-white">{index + 1}</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
