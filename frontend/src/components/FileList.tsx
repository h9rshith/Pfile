import { ArrowDown, ArrowUp, Eye, FileImage, FileSpreadsheet, FileText, FileType, Loader2, Presentation, Trash2 } from 'lucide-react';
import type { UploadedFile } from '../lib/api';
import { apiUrl } from '../lib/api';
import { classNames, formatBytes, withPreviewWidth } from '../lib/utils';

interface FileListProps {
  files: UploadedFile[];
  busy?: boolean;
  onRemove: (file: UploadedFile) => void;
  onMove: (file: UploadedFile, direction: -1 | 1) => void;
  onPreview: (file: UploadedFile) => void;
}

function KindIcon({ kind }: { kind: UploadedFile['kind'] }) {
  switch (kind) {
    case 'word':
      return <FileText className="h-6 w-6" aria-hidden="true" />;
    case 'slides':
      return <Presentation className="h-6 w-6" aria-hidden="true" />;
    case 'sheets':
      return <FileSpreadsheet className="h-6 w-6" aria-hidden="true" />;
    case 'image':
      return <FileImage className="h-6 w-6" aria-hidden="true" />;
    case 'text':
    case 'html':
      return <FileType className="h-6 w-6" aria-hidden="true" />;
    default:
      return <FileText className="h-6 w-6" aria-hidden="true" />;
  }
}

export function FileThumb({ file, size = 'md' }: { file: UploadedFile; size?: 'md' | 'sm' }) {
  const hasThumb = (file.kind === 'pdf' || file.kind === 'image') && file.previews.length > 0;
  const box = size === 'sm' ? 'h-10 w-10 rounded-lg' : 'h-[68px] w-[68px] rounded-xl';
  return (
    <div className={classNames('relative flex shrink-0 items-center justify-center overflow-hidden border border-slate-200/80 bg-slate-50 text-slate-500 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-300', box)}>
      {hasThumb ? (
        <img
          src={apiUrl(withPreviewWidth(file.previews[0], size === 'sm' ? 120 : 220))}
          alt={`Preview of ${file.name}`}
          loading="lazy"
          className="h-full w-full object-cover"
          onError={(event) => {
            event.currentTarget.style.display = 'none';
          }}
        />
      ) : (
        <KindIcon kind={file.kind} />
      )}
      {file.kind === 'pdf' && !file.encrypted && file.page_count ? (
        <span className="absolute bottom-1 right-1 rounded-md bg-slate-900/80 px-1.5 py-0.5 text-[9px] font-bold leading-none text-white backdrop-blur-sm">
          {file.page_count}p
        </span>
      ) : null}
    </div>
  );
}

export function FileList({ files, busy = false, onRemove, onMove, onPreview }: FileListProps) {
  return (
    <ul className="space-y-2.5" aria-label="Uploaded files" aria-busy={busy}>
      {files.map((file, index) => {
        const canPreview = file.previews.length > 0;
        return (
          <li
            key={file.id}
            className="group flex items-center gap-3.5 rounded-2xl border border-slate-200/80 bg-white p-3 shadow-[0_1px_2px_rgba(15,23,42,0.03)] transition-all duration-200 hover:border-brand-200 hover:shadow-soft dark:border-white/[0.08] dark:bg-white/[0.025] dark:hover:border-brand-400/30 sm:gap-4 sm:p-3.5"
          >
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-[11px] font-bold text-slate-500 dark:bg-white/[0.06] dark:text-slate-300" aria-hidden="true">
              {index + 1}
            </span>
            <FileThumb file={file} />
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-bold text-slate-900 dark:text-white" title={file.name}>
                {file.name}
              </p>
              <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
                <span className="rounded-md bg-slate-100 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide text-slate-600 dark:bg-white/[0.07] dark:text-slate-300">{file.ext}</span>
                <span>{formatBytes(file.size)}</span>
                {file.page_count ? <span>· {file.page_count} page{file.page_count === 1 ? '' : 's'}</span> : null}
                {file.encrypted ? <span className="font-semibold text-amber-600 dark:text-amber-300">· Password protected</span> : null}
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-0.5 sm:gap-1">
              {canPreview && (
                <button
                  type="button"
                  onClick={() => onPreview(file)}
                  className="inline-flex h-9 w-9 items-center justify-center rounded-xl text-slate-500 transition-colors hover:bg-brand-50 hover:text-brand-600 focus-visible:ring-2 focus-visible:ring-brand-500 dark:text-slate-400 dark:hover:bg-brand-500/10 dark:hover:text-brand-300"
                  aria-label={`Preview ${file.name}`}
                  title="Preview"
                >
                  <Eye className="h-[17px] w-[17px]" aria-hidden="true" />
                </button>
              )}
              {files.length > 1 && (
                <>
                  <button
                    type="button"
                    disabled={index === 0 || busy}
                    onClick={() => onMove(file, -1)}
                    className="hidden h-9 w-9 items-center justify-center rounded-xl text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 focus-visible:ring-2 focus-visible:ring-brand-500 disabled:cursor-not-allowed disabled:opacity-30 sm:inline-flex dark:text-slate-400 dark:hover:bg-white/[0.06] dark:hover:text-white"
                    aria-label={`Move ${file.name} up`}
                    title="Move up"
                  >
                    <ArrowUp className="h-[17px] w-[17px]" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    disabled={index === files.length - 1 || busy}
                    onClick={() => onMove(file, 1)}
                    className="hidden h-9 w-9 items-center justify-center rounded-xl text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 focus-visible:ring-2 focus-visible:ring-brand-500 disabled:cursor-not-allowed disabled:opacity-30 sm:inline-flex dark:text-slate-400 dark:hover:bg-white/[0.06] dark:hover:text-white"
                    aria-label={`Move ${file.name} down`}
                    title="Move down"
                  >
                    <ArrowDown className="h-[17px] w-[17px]" aria-hidden="true" />
                  </button>
                </>
              )}
              <button
                type="button"
                disabled={busy}
                onClick={() => onRemove(file)}
                className="inline-flex h-9 w-9 items-center justify-center rounded-xl text-slate-500 transition-colors hover:bg-rose-50 hover:text-rose-600 focus-visible:ring-2 focus-visible:ring-rose-500 disabled:opacity-40 dark:text-slate-400 dark:hover:bg-rose-500/10 dark:hover:text-rose-300"
                aria-label={`Remove ${file.name}`}
                title="Remove file"
              >
                {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Trash2 className="h-[17px] w-[17px]" aria-hidden="true" />}
              </button>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
