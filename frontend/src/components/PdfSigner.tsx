import { useCallback, useEffect, useRef, useState, type MouseEvent as ReactMouseEvent, type PointerEvent as ReactPointerEvent } from 'react';
import { Check, Eraser, PenTool, Trash2 } from 'lucide-react';
import type { UploadedFile } from '../lib/api';
import { classNames } from '../lib/utils';
import { PageStage } from './PageStage';

export interface SignatureOp {
  id: string;
  page: number;
  x: number;
  y: number;
  w: number;
  h: number;
  dataUrl: string;
}

type SignaturePayload = Omit<SignatureOp, 'id'>;

interface PdfSignerProps {
  file: UploadedFile;
  disabled?: boolean;
  onChange: (options: { signatures: SignaturePayload[] }, ready: boolean) => void;
}

const CANVAS_W = 560;
const CANVAS_H = 170;

function clamp(value: number, low: number, high: number): number {
  return Math.max(low, Math.min(high, value));
}

function round4(value: number): number {
  return Math.round(value * 10000) / 10000;
}

export function PdfSigner({ file, disabled = false, onChange }: PdfSignerProps) {
  const [page, setPage] = useState(0);
  const [widthFrac, setWidthFrac] = useState(0.3);
  const [ink, setInk] = useState('#0F172A');
  const [signatures, setSignatures] = useState<SignatureOp[]>([]);
  const [signatureData, setSignatureData] = useState<string | null>(null);
  const [placing, setPlacing] = useState(false);
  const [hasDrawn, setHasDrawn] = useState(false);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const drawingRef = useRef(false);
  const lastPoint = useRef<{ x: number; y: number } | null>(null);
  const hasInkRef = useRef(false);

  const pageSize = file.page_sizes?.[page] || [595, 842];
  const pageW = Number(pageSize[0]) || 595;
  const pageH = Number(pageSize[1]) || 842;

  useEffect(() => {
    onChange(
      { signatures: signatures.map((item) => ({ page: item.page, x: item.x, y: item.y, w: item.w, h: item.h, dataUrl: item.dataUrl })) },
      signatures.length > 0,
    );
  }, [signatures, onChange]);

  const clearPad = useCallback(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext('2d');
    if (canvas && ctx) {
      ctx.clearRect(0, 0, CANVAS_W, CANVAS_H);
    }
    hasInkRef.current = false;
    drawingRef.current = false;
    lastPoint.current = null;
    setHasDrawn(false);
    setSignatureData(null);
    setPlacing(false);
  }, []);

  useEffect(() => {
    // Reset the pad when a different file is selected.
    clearPad();
    setSignatures([]);
    setPage(0);
  }, [file.id, clearPad]);

  const pointFromEvent = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    return {
      x: ((event.clientX - rect.left) / Math.max(rect.width, 1)) * CANVAS_W,
      y: ((event.clientY - rect.top) / Math.max(rect.height, 1)) * CANVAS_H,
    };
  };

  const handleCanvasDown = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    if (disabled || event.button !== 0) return;
    const ctx = event.currentTarget.getContext('2d');
    if (!ctx) return;
    event.preventDefault();
    try {
      event.currentTarget.setPointerCapture(event.pointerId);
    } catch {
      // ignore
    }
    const point = pointFromEvent(event);
    drawingRef.current = true;
    lastPoint.current = point;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.strokeStyle = ink;
    ctx.lineWidth = 4.6;
    ctx.beginPath();
    ctx.arc(point.x, point.y, 1.6, 0, Math.PI * 2);
    ctx.fillStyle = ink;
    ctx.fill();
    // Starting point so quick taps and short strokes still leave a mark.
    ctx.beginPath();
    ctx.moveTo(point.x, point.y);
    ctx.lineTo(point.x + 0.1, point.y + 0.1);
    ctx.stroke();
    hasInkRef.current = true;
    setHasDrawn(true);
    if (signatureData) {
      setSignatureData(null);
      setPlacing(false);
    }
  };

  const handleCanvasMove = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    if (!drawingRef.current) return;
    const ctx = event.currentTarget.getContext('2d');
    const point = pointFromEvent(event);
    const last = lastPoint.current;
    if (!ctx || !last) return;
    ctx.strokeStyle = ink;
    ctx.lineWidth = 4.6;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.beginPath();
    ctx.moveTo(last.x, last.y);
    const mid = { x: (last.x + point.x) / 2, y: (last.y + point.y) / 2 };
    ctx.quadraticCurveTo(last.x, last.y, mid.x, mid.y);
    ctx.stroke();
    lastPoint.current = point;
  };

  const handleCanvasUp = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    if (!drawingRef.current) return;
    drawingRef.current = false;
    lastPoint.current = null;
    try {
      event.currentTarget.releasePointerCapture(event.pointerId);
    } catch {
      // ignore
    }
  };

  const useSignature = () => {
    const canvas = canvasRef.current;
    if (!canvas || !hasInkRef.current) return;
    setSignatureData(canvas.toDataURL('image/png'));
    setPlacing(true);
  };

  const handleStageClick = (event: ReactMouseEvent<HTMLDivElement>) => {
    if (disabled || !placing || !signatureData) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const px = clamp((event.clientX - rect.left) / Math.max(rect.width, 1), 0, 1);
    const py = clamp((event.clientY - rect.top) / Math.max(rect.height, 1), 0, 1);
    const w = widthFrac;
    const h = clamp((w * (pageW / pageH)) / (CANVAS_W / CANVAS_H), 0.02, 0.5);
    const x = clamp(px - w / 2, 0.004, 0.996 - w);
    const y = clamp(py - h / 2, 0.004, 0.996 - h);
    const id = `sig_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
    setSignatures((current) => [...current, { id, page, x: round4(x), y: round4(y), w: round4(w), h: round4(h), dataUrl: signatureData }]);
  };

  const removeSignature = (id: string) => setSignatures((current) => current.filter((item) => item.id !== id));
  const pageSigs = signatures.filter((item) => item.page === page);

  return (
    <div>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,0.85fr)]">
        <div>
          <div className="mb-4 rounded-2xl border border-slate-200/80 bg-slate-50/70 p-4 dark:border-white/[0.08] dark:bg-white/[0.025]">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="text-xs font-bold uppercase tracking-[0.12em] text-slate-500 dark:text-slate-400">Step 1 · Draw your signature</p>
                <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">Use a mouse, trackpad, stylus or finger.</p>
              </div>
              <div className="flex items-center gap-2">
                <label htmlFor="signature-ink" className="text-[11px] font-semibold text-slate-500 dark:text-slate-400">Ink</label>
                <input id="signature-ink" type="color" value={ink} onChange={(event) => setInk(event.target.value)} className="h-8 w-10 cursor-pointer rounded-lg border border-slate-200 bg-white p-0.5 dark:border-white/10 dark:bg-white/[0.04]" />
              </div>
            </div>
            <div className="relative overflow-hidden rounded-xl border border-dashed border-slate-300 bg-white shadow-inner dark:border-white/15">
              <span className="pointer-events-none absolute inset-x-8 bottom-9 border-b border-dashed border-slate-200 dark:border-white/10" aria-hidden="true" />
              <span className="pointer-events-none absolute bottom-2 left-4 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-300 dark:text-slate-600" aria-hidden="true">Sign above this line</span>
              <canvas
                ref={canvasRef}
                width={CANVAS_W}
                height={CANVAS_H}
                onPointerDown={handleCanvasDown}
                onPointerMove={handleCanvasMove}
                onPointerUp={handleCanvasUp}
                onPointerCancel={handleCanvasUp}
                className="block h-auto w-full cursor-crosshair touch-none"
                style={{ aspectRatio: `${CANVAS_W} / ${CANVAS_H}` }}
                aria-label="Signature drawing pad"
              />
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <button type="button" onClick={clearPad} disabled={disabled || (!hasDrawn && !signatureData)} className="btn-secondary !px-3 !py-2 !text-xs">
                <Eraser className="h-3.5 w-3.5" aria-hidden="true" /> Clear pad
              </button>
              <button
                type="button"
                onClick={useSignature}
                disabled={disabled || !hasDrawn}
                className={classNames('!px-3.5 !py-2 !text-xs', placing && signatureData ? 'btn-secondary !border-emerald-400 !text-emerald-700 dark:!text-emerald-300' : 'btn-primary')}
              >
                {placing && signatureData ? <Check className="h-3.5 w-3.5" aria-hidden="true" /> : <PenTool className="h-3.5 w-3.5" aria-hidden="true" />}
                {placing && signatureData ? 'Placement active' : 'Use this signature'}
              </button>
              {placing && signatureData && (
                <button type="button" onClick={() => setPlacing(false)} className="btn-ghost !px-2.5 !py-2 !text-xs">
                  Stop placing
                </button>
              )}
            </div>
            <div className="mt-3">
              <label htmlFor="signature-width" className="label !mb-1 !text-xs">Signature width <span className="font-normal text-slate-400">({Math.round(widthFrac * 100)}% of page width)</span></label>
              <input id="signature-width" type="range" min={0.15} max={0.6} step={0.01} value={widthFrac} onChange={(event) => setWidthFrac(Number(event.target.value))} className="h-2 w-full cursor-pointer accent-brand-600" />
            </div>
          </div>
        </div>

        <div className="flex flex-col justify-center rounded-2xl border border-dashed border-slate-300 bg-slate-50/50 p-5 text-center dark:border-white/15 dark:bg-white/[0.02]">
          {signingStep(signatureData, placing, signatures.length)}
        </div>
      </div>

      <div className="mt-5">
        <PageStage
          file={file}
          page={page}
          onPageChange={(next) => { setPage(next); }}
          onClick={handleStageClick}
          pointerEnabled={Boolean(signatureData && placing) && !disabled}
          overlayStyle={{ cursor: signatureData && placing ? 'copy' : 'default' }}
        >
          {pageSigs.map((sig) => (
            <img
              key={sig.id}
              src={sig.dataUrl}
              alt={`Signature on page ${sig.page + 1}`}
              draggable={false}
              className="pointer-events-none absolute select-none object-fill drop-shadow-sm"
              style={{ left: `${sig.x * 100}%`, top: `${sig.y * 100}%`, width: `${sig.w * 100}%`, height: `${sig.h * 100}%` }}
            />
          ))}
        </PageStage>
      </div>

      <div className="mt-4 rounded-2xl border border-slate-200/80 bg-white p-4 dark:border-white/[0.08] dark:bg-white/[0.02]">
        <div className="flex items-center justify-between gap-3">
          <h3 className="text-xs font-bold uppercase tracking-[0.12em] text-slate-500 dark:text-slate-400">Placed signatures ({signatures.length})</h3>
          <span className="text-[11px] text-slate-400">Click the page to add another copy</span>
        </div>
        {signatures.length === 0 ? (
          <p className="mt-2 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
            No signature placed yet. Draw above, choose “Use this signature”, then click on the page where it should appear. You can place it on more than one page.
          </p>
        ) : (
          <ul className="mt-3 space-y-1.5">
            {signatures.map((sig) => (
              <li key={sig.id} className="flex items-center gap-3 rounded-xl bg-slate-50 px-3 py-2 text-xs dark:bg-white/[0.035]">
                <img src={sig.dataUrl} alt="" className="h-8 w-20 rounded border border-slate-200 bg-white object-contain dark:border-white/10" />
                <span className="flex-1 font-semibold text-slate-700 dark:text-slate-200">Page {sig.page + 1} · {Math.round(sig.w * 100)}% width</span>
                <button type="button" onClick={() => removeSignature(sig.id)} disabled={disabled} className="inline-flex h-7 w-7 items-center justify-center rounded-lg text-slate-400 transition-colors hover:bg-rose-50 hover:text-rose-600 focus-visible:ring-2 focus-visible:ring-rose-500 dark:hover:bg-rose-500/10 dark:hover:text-rose-300" aria-label={`Remove signature on page ${sig.page + 1}`}>
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function signingStep(signatureData: string | null, placing: boolean, placed: number) {
  if (!signatureData) {
    return (
      <>
        <span className="mx-auto inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-white text-brand-600 shadow-sm ring-1 ring-slate-200/80 dark:bg-white/[0.05] dark:text-brand-300 dark:ring-white/10">
          <PenTool className="h-5 w-5" aria-hidden="true" />
        </span>
        <p className="mt-3 text-sm font-bold text-slate-800 dark:text-slate-100">Step 2 · Place it on the page</p>
        <p className="mt-1.5 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
          Draw your signature and press “Use this signature”. The preview below becomes clickable, and every click adds one signature.
        </p>
      </>
    );
  }
  if (!placing) {
    return (
      <>
        <span className="mx-auto inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-white text-emerald-600 shadow-sm ring-1 ring-slate-200/80 dark:bg-white/[0.05] dark:text-emerald-300 dark:ring-white/10">
          <Check className="h-5 w-5" aria-hidden="true" />
        </span>
        <p className="mt-3 text-sm font-bold text-slate-800 dark:text-slate-100">Signature ready</p>
        <p className="mt-1.5 text-xs leading-relaxed text-slate-500 dark:text-slate-400">Press “Use this signature” again to switch placement back on.</p>
      </>
    );
  }
  return (
    <>
      <span className="relative mx-auto inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-600 text-white shadow-sm">
        <span className="absolute inset-0 rounded-2xl border border-emerald-400/60 animate-pulse-ring" aria-hidden="true" />
        <PenTool className="h-5 w-5" aria-hidden="true" />
      </span>
      <p className="mt-3 text-sm font-bold text-slate-800 dark:text-slate-100">Click the page to sign</p>
      <p className="mt-1.5 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
        {placed === 0 ? 'Your signature will be centred where you click.' : `${placed} signature${placed === 1 ? '' : 's'} placed. Click again to add more, or press “Stop placing”.`} Use Prev/Next to reach other pages.
      </p>
    </>
  );
}
