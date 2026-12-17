import type { CSSProperties, MouseEvent as ReactMouseEvent, PointerEvent as ReactPointerEvent, ReactNode } from 'react';
import { ChevronLeft, ChevronRight, Lock } from 'lucide-react';
import type { UploadedFile } from '../lib/api';
import { apiUrl } from '../lib/api';
import { withPreviewWidth } from '../lib/utils';

interface PageStageProps {
  file: UploadedFile;
  page: number;
  onPageChange: (page: number) => void;
  onPointerDown?: (event: ReactPointerEvent<HTMLDivElement>) => void;
  onPointerMove?: (event: ReactPointerEvent<HTMLDivElement>) => void;
  onPointerUp?: (event: ReactPointerEvent<HTMLDivElement>) => void;
  onClick?: (event: ReactMouseEvent<HTMLDivElement>) => void;
  pointerEnabled?: boolean;
  overlayStyle?: CSSProperties;
  children?: ReactNode;
}

/** Shows one real PDF page rendered by the backend and lets editors overlay normalised coordinates. */
export function PageStage({
  file,
  page,
  onPageChange,
  onPointerDown,
  onPointerMove,
  onPointerUp,
  onClick,
  pointerEnabled = true,
  overlayStyle,
  children,
}: PageStageProps) {
  const pageCount = file.previews.length;
  if (pageCount === 0) {
    return (
      <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-amber-300 bg-amber-50/70 px-6 py-12 text-center dark:border-amber-400/25 dark:bg-amber-400/[0.06]">
        <Lock className="h-7 w-7 text-amber-600 dark:text-amber-300" aria-hidden="true" />
        <p className="mt-3 text-sm font-bold text-amber-900 dark:text-amber-100">A live preview is not available for this PDF</p>
        <p className="mt-1 max-w-sm text-xs leading-relaxed text-amber-800/80 dark:text-amber-200/80">
          This file is password protected. Remove the password with Unlock PDF first, then open this tool again to edit or sign it visually.
        </p>
      </div>
    );
  }

  const safePage = Math.max(0, Math.min(page, pageCount - 1));
  const size = file.page_sizes?.[safePage] || [595, 842];
  const pageW = Number(size[0]) || 595;
  const pageH = Number(size[1]) || 842;
  const ratio = Math.min(2.4, Math.max(0.35, pageW / pageH));
  const previewUrl = file.previews[safePage];

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs font-bold uppercase tracking-[0.14em] text-slate-500 dark:text-slate-400">
          Page {safePage + 1} of {pageCount}
        </p>
        {pageCount > 1 && (
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => onPageChange(Math.max(0, safePage - 1))}
              disabled={safePage === 0}
              className="btn-secondary !px-3 !py-1.5"
              aria-label="Previous page"
            >
              <ChevronLeft className="h-4 w-4" aria-hidden="true" /> Prev
            </button>
            <button
              type="button"
              onClick={() => onPageChange(Math.min(pageCount - 1, safePage + 1))}
              disabled={safePage >= pageCount - 1}
              className="btn-secondary !px-3 !py-1.5"
              aria-label="Next page"
            >
              Next <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        )}
      </div>

      <div className="flex justify-center rounded-2xl border border-slate-200/80 bg-slate-100/80 p-3 sm:p-5 dark:border-white/[0.08] dark:bg-[#070D1B]/70">
        <div
          className="relative w-full overflow-hidden rounded-lg bg-white shadow-[0_18px_50px_-20px_rgba(15,23,42,0.45)] ring-1 ring-slate-900/10 dark:ring-white/10"
          style={{ aspectRatio: `${pageW} / ${pageH}`, width: `min(100%, ${Math.round(ratio * 660)}px)` }}
        >
          <img
            key={previewUrl}
            src={apiUrl(withPreviewWidth(previewUrl, 1100))}
            alt={`${file.name} — page ${safePage + 1}`}
            className="pointer-events-none absolute inset-0 h-full w-full select-none object-fill"
            draggable={false}
          />
          <div
            className="absolute inset-0"
            style={{ containerType: 'inline-size', touchAction: pointerEnabled ? 'none' : 'auto', cursor: pointerEnabled ? 'crosshair' : 'default', ...overlayStyle }}
            onPointerDown={pointerEnabled ? onPointerDown : undefined}
            onPointerMove={pointerEnabled ? onPointerMove : undefined}
            onPointerUp={pointerEnabled ? onPointerUp : undefined}
            onPointerCancel={pointerEnabled ? onPointerUp : undefined}
            onClick={onClick}
          >
            {children}
          </div>
        </div>
      </div>
    </div>
  );
}
