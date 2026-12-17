import { useCallback, useEffect, useRef, useState, type ChangeEvent, type MouseEvent as ReactMouseEvent, type PointerEvent as ReactPointerEvent } from 'react';
import { Circle, Eraser, Highlighter, ImagePlus, Minus, MousePointer2, RotateCcw, Square, Trash2, Type } from 'lucide-react';
import type { UploadedFile } from '../lib/api';
import { classNames } from '../lib/utils';
import { PageStage } from './PageStage';
import { imageToDataUrl } from './DynamicField';

type EditTool = 'select' | 'text' | 'highlight' | 'rect' | 'ellipse' | 'line';

export interface EditOp {
  id: string;
  type: 'text' | 'rect' | 'ellipse' | 'line' | 'highlight' | 'image';
  page: number;
  x?: number;
  y?: number;
  w?: number;
  h?: number;
  x1?: number;
  y1?: number;
  x2?: number;
  y2?: number;
  text?: string;
  fontSize?: number;
  color?: string;
  bold?: boolean;
  align?: 'left' | 'center' | 'right';
  strokeWidth?: number;
  opacity?: number;
  fill?: string;
  dataUrl?: string;
}

type EditOpPayload = Omit<EditOp, 'id'>;

interface PdfEditorProps {
  file: UploadedFile;
  disabled?: boolean;
  onChange: (options: { ops: Array<Omit<EditOp, 'id'>> }, ready: boolean) => void;
}

interface Draft {
  tool: EditTool;
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

function clamp(value: number, low: number, high: number): number {
  return Math.max(low, Math.min(high, value));
}

function round(value: number | undefined): number {
  return Math.round((value ?? 0) * 10000) / 10000;
}

function rgba(hex: string | undefined, alpha: number): string {
  let clean = (hex || '#2563EB').replace('#', '');
  if (clean.length === 3) clean = clean.split('').map((ch) => ch + ch).join('');
  if (!/^[0-9a-fA-F]{6}$/.test(clean)) clean = '2563EB';
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${clamp(alpha, 0, 1)})`;
}

function stripOps(ops: EditOp[]): EditOpPayload[] {
  return ops.map((op) => {
    const payload: EditOpPayload = {
      type: op.type, page: op.page, x: op.x, y: op.y, w: op.w, h: op.h,
      x1: op.x1, y1: op.y1, x2: op.x2, y2: op.y2, text: op.text, fontSize: op.fontSize,
      color: op.color, bold: op.bold, align: op.align, strokeWidth: op.strokeWidth,
      opacity: op.opacity, fill: op.fill, dataUrl: op.dataUrl,
    };
    (Object.keys(payload) as Array<keyof EditOpPayload>).forEach((key) => {
      if (payload[key] === undefined) delete payload[key];
    });
    return payload;
  });
}

function describeOp(op: EditOp): string {
  switch (op.type) {
    case 'text':
      return `Text: “${(op.text || '').slice(0, 34)}${(op.text || '').length > 34 ? '…' : ''}”`;
    case 'highlight':
      return 'Highlight';
    case 'rect':
      return 'Rectangle';
    case 'ellipse':
      return 'Ellipse';
    case 'line':
      return 'Line';
    default:
      return 'Image';
  }
}

const TOOL_BUTTONS: Array<{ id: EditTool; label: string; icon: typeof Type }> = [
  { id: 'select', label: 'Select', icon: MousePointer2 },
  { id: 'text', label: 'Text', icon: Type },
  { id: 'highlight', label: 'Highlight', icon: Highlighter },
  { id: 'rect', label: 'Rectangle', icon: Square },
  { id: 'ellipse', label: 'Ellipse', icon: Circle },
  { id: 'line', label: 'Line', icon: Minus },
];

export function PdfEditor({ file, disabled = false, onChange }: PdfEditorProps) {
  const [page, setPage] = useState(0);
  const [activeTool, setActiveTool] = useState<EditTool>('select');
  const [ops, setOps] = useState<EditOp[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [draftText, setDraftText] = useState('New text');
  const [imageError, setImageError] = useState('');
  const imageInput = useRef<HTMLInputElement>(null);

  const selected = ops.find((op) => op.id === selectedId) || null;
  const pageSize = file.page_sizes?.[page] || [595, 842];
  const pageW = Number(pageSize[0]) || 595;
  const pageH = Number(pageSize[1]) || 842;

  useEffect(() => {
    onChange({ ops: stripOps(ops) }, ops.length > 0);
  }, [ops, onChange]);

  const addOp = useCallback((op: Omit<EditOp, 'id'>) => {
    const id = `op_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    setOps((current) => [...current, { ...op, id }]);
    setSelectedId(id);
  }, []);

  const normPoint = (event: ReactPointerEvent<HTMLDivElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    return {
      x: clamp((event.clientX - rect.left) / Math.max(rect.width, 1), 0, 1),
      y: clamp((event.clientY - rect.top) / Math.max(rect.height, 1), 0, 1),
    };
  };

  const handlePointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (disabled || event.button !== 0) return;
    if (activeTool === 'select') return;
    const point = normPoint(event);
    if (activeTool === 'text') {
      const text = draftText.trim() || 'New text';
      addOp({ type: 'text', page, x: round(clamp(point.x - 0.01, 0, 0.66)), y: round(clamp(point.y - 0.03, 0, 0.9)), w: 0.33, h: 0.08, text, fontSize: 16, color: '#111827', bold: false, align: 'left' });
      setActiveTool('select');
      return;
    }
    event.preventDefault();
    try {
      event.currentTarget.setPointerCapture(event.pointerId);
    } catch {
      // Pointer capture is a nicety; drawing still works without it.
    }
    setSelectedId(null);
    setDraft({ tool: activeTool, x0: point.x, y0: point.y, x1: point.x, y1: point.y });
  };

  const handlePointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!draft) return;
    const point = normPoint(event);
    setDraft({ ...draft, x1: point.x, y1: point.y });
  };

  const handlePointerUp = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!draft) return;
    const point = normPoint(event);
    try {
      event.currentTarget.releasePointerCapture(event.pointerId);
    } catch {
      // ignore
    }
    const { tool, x0, y0 } = draft;
    const x1 = point.x;
    const y1 = point.y;
    setDraft(null);
    if (tool === 'line') {
      const length = Math.hypot(x1 - x0, y1 - y0);
      if (length < 0.02) return;
      addOp({ type: 'line', page, x1: round(x0), y1: round(y0), x2: round(x1), y2: round(y1), color: '#DC2626', strokeWidth: 3, opacity: 0.9 });
    } else {
      const x = Math.min(x0, x1);
      const y = Math.min(y0, y1);
      const w = Math.abs(x1 - x0);
      const h = Math.abs(y1 - y0);
      if (w < 0.012 || h < 0.008) return;
      if (tool === 'highlight') {
        addOp({ type: 'highlight', page, x: round(x), y: round(y), w: round(w), h: round(h), color: '#FDE047', opacity: 0.45 });
      } else if (tool === 'rect') {
        addOp({ type: 'rect', page, x: round(x), y: round(y), w: round(w), h: round(h), color: '#2563EB', strokeWidth: 2, opacity: 0.9 });
      } else if (tool === 'ellipse') {
        addOp({ type: 'ellipse', page, x: round(x), y: round(y), w: round(w), h: round(h), color: '#059669', strokeWidth: 2, opacity: 0.9 });
      }
    }
    setActiveTool('select');
  };

  const handleImageFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const chosen = event.target.files?.[0];
    event.target.value = '';
    if (!chosen) return;
    setImageError('');
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(chosen.type)) {
      setImageError('Choose a PNG, JPG or WebP image.');
      return;
    }
    try {
      const dataUrl = await imageToDataUrl(chosen, 1400);
      const dims = await new Promise<{ w: number; h: number }>((resolve, reject) => {
        const img = new Image();
        img.onload = () => resolve({ w: img.naturalWidth, h: img.naturalHeight });
        img.onerror = () => reject(new Error('invalid'));
        img.src = dataUrl;
      });
      const w = 0.3;
      const h = clamp((w * (pageW / pageH)) / (dims.w / Math.max(1, dims.h)), 0.04, 0.8);
      addOp({ type: 'image', page, x: round((1 - w) / 2), y: round(clamp(0.42 - h / 2, 0.02, 0.98 - h)), w, h, dataUrl });
    } catch {
      setImageError('This image could not be read. Try another file.');
    }
  };

  const updateSelected = (patch: Partial<EditOp>) => {
    if (!selectedId) return;
    setOps((current) => current.map((op) => (op.id === selectedId ? { ...op, ...patch } : op)));
  };

  const removeOp = (id: string) => {
    setOps((current) => current.filter((op) => op.id !== id));
    if (selectedId === id) setSelectedId(null);
  };

  const pageOps = ops.filter((op) => op.page === page);

  const renderOp = (op: EditOp) => {
    const interactive = activeTool === 'select' && !disabled;
    const isSelected = op.id === selectedId;
    const selectProps = interactive
      ? {
          onClick: (event: ReactMouseEvent) => {
            event.stopPropagation();
            setSelectedId(op.id);
          },
          onPointerDown: (event: ReactPointerEvent) => event.stopPropagation(),
        }
      : {};
    const common = {
      key: op.id,
      'aria-label': describeOp(op),
      ...selectProps,
    };
    if (op.type === 'text') {
      return (
        <div
          {...common}
          className={classNames('absolute overflow-hidden whitespace-pre-wrap break-words leading-[1.15]', isSelected && 'outline outline-2 outline-offset-2 outline-brand-500', interactive && 'cursor-pointer')}
          style={{
            left: `${(op.x || 0) * 100}%`, top: `${(op.y || 0) * 100}%`, width: `${(op.w || 0) * 100}%`, height: `${(op.h || 0) * 100}%`,
            color: op.color || '#111827', fontWeight: op.bold ? 700 : 400, textAlign: op.align || 'left',
            fontSize: `${((op.fontSize || 16) / pageW) * 100}cqw`, pointerEvents: interactive ? 'auto' : 'none',
          }}
        >
          {op.text}
        </div>
      );
    }
    if (op.type === 'highlight') {
      return (
        <div
          {...common}
          className={classNames('absolute', isSelected && 'outline outline-2 outline-brand-500', interactive && 'cursor-pointer')}
          style={{
            left: `${(op.x || 0) * 100}%`, top: `${(op.y || 0) * 100}%`, width: `${(op.w || 0) * 100}%`, height: `${(op.h || 0) * 100}%`,
            background: rgba(op.color, op.opacity ?? 0.45), pointerEvents: interactive ? 'auto' : 'none',
          }}
        />
      );
    }
    if (op.type === 'rect' || op.type === 'ellipse') {
      return (
        <div
          {...common}
          className={classNames('absolute', op.type === 'ellipse' && 'rounded-full', isSelected && 'outline outline-2 outline-offset-2 outline-brand-500', interactive && 'cursor-pointer')}
          style={{
            left: `${(op.x || 0) * 100}%`, top: `${(op.y || 0) * 100}%`, width: `${(op.w || 0) * 100}%`, height: `${(op.h || 0) * 100}%`,
            background: rgba(op.color, op.opacity ?? 0.9),
            border: op.strokeWidth && op.strokeWidth > 0 ? `${Math.max(1, op.strokeWidth * 0.8)}px solid ${op.color || '#2563EB'}` : 'none',
            pointerEvents: interactive ? 'auto' : 'none',
          }}
        />
      );
    }
    if (op.type === 'line') {
      return (
        <svg key={op.id} className="pointer-events-none absolute inset-0 h-full w-full overflow-visible" viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-hidden="true">
          <line
            x1={(op.x1 || 0) * 1000} y1={(op.y1 || 0) * 1000} x2={(op.x2 || 0) * 1000} y2={(op.y2 || 0) * 1000}
            stroke={op.color || '#DC2626'} strokeWidth={op.strokeWidth || 3} strokeLinecap="round"
            strokeOpacity={op.opacity ?? 0.9} vectorEffect="non-scaling-stroke"
          />
        </svg>
      );
    }
    return (
      <img
        {...common}
        src={op.dataUrl}
        alt="Image annotation"
        draggable={false}
        className={classNames('absolute select-none object-fill', isSelected && 'outline outline-2 outline-offset-2 outline-brand-500', interactive && 'cursor-pointer')}
        style={{ left: `${(op.x || 0) * 100}%`, top: `${(op.y || 0) * 100}%`, width: `${(op.w || 0) * 100}%`, height: `${(op.h || 0) * 100}%`, pointerEvents: interactive ? 'auto' : 'none' }}
      />
    );
  };

  const draftBox = draft && draft.tool !== 'line'
    ? { x: Math.min(draft.x0, draft.x1), y: Math.min(draft.y0, draft.y1), w: Math.abs(draft.x1 - draft.x0), h: Math.abs(draft.y1 - draft.y0) }
    : null;

  return (
    <div>
      <input ref={imageInput} type="file" accept="image/png,image/jpeg,image/webp" className="sr-only" onChange={handleImageFile} disabled={disabled} />

      <div className="mb-3 flex flex-wrap items-center gap-1.5" role="toolbar" aria-label="PDF edit tools">
        {TOOL_BUTTONS.map((item) => {
          const Icon = item.icon;
          const active = activeTool === item.id;
          return (
            <button
              key={item.id}
              type="button"
              disabled={disabled}
              onClick={() => setActiveTool(item.id)}
              aria-pressed={active}
              className={classNames(
                'inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-bold transition-all focus-visible:ring-2 focus-visible:ring-brand-500 disabled:opacity-45',
                active ? 'bg-brand-600 text-white shadow-[0_8px_20px_-10px_rgba(47,107,255,0.9)]' : 'bg-slate-100 text-slate-600 hover:bg-slate-200 hover:text-slate-900 dark:bg-white/[0.05] dark:text-slate-300 dark:hover:bg-white/[0.09] dark:hover:text-white',
              )}
            >
              <Icon className="h-3.5 w-3.5" aria-hidden="true" /> {item.label}
            </button>
          );
        })}
        <button
          type="button"
          disabled={disabled}
          onClick={() => imageInput.current?.click()}
          className="inline-flex items-center gap-1.5 rounded-xl bg-slate-100 px-3 py-2 text-xs font-bold text-slate-600 transition-all hover:bg-slate-200 hover:text-slate-900 focus-visible:ring-2 focus-visible:ring-brand-500 disabled:opacity-45 dark:bg-white/[0.05] dark:text-slate-300 dark:hover:bg-white/[0.09] dark:hover:text-white"
        >
          <ImagePlus className="h-3.5 w-3.5" aria-hidden="true" /> Image
        </button>
        <span className="ml-auto flex items-center gap-1">
          <button type="button" disabled={disabled || ops.length === 0} onClick={() => setOps((current) => current.slice(0, -1))} className="btn-ghost !px-2.5 !py-2 !text-xs" title="Undo last edit">
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" /> Undo
          </button>
          <button type="button" disabled={disabled || ops.length === 0} onClick={() => { setOps([]); setSelectedId(null); }} className="btn-ghost !px-2.5 !py-2 !text-xs" title="Clear all edits">
            <Eraser className="h-3.5 w-3.5" aria-hidden="true" /> Clear
          </button>
        </span>
      </div>

      {activeTool === 'text' && (
        <div className="mb-3 flex flex-col gap-2 rounded-2xl border border-brand-200/70 bg-brand-50/70 p-3 sm:flex-row sm:items-center dark:border-brand-400/20 dark:bg-brand-500/[0.07]">
          <label htmlFor="editor-place-text" className="shrink-0 text-xs font-bold text-brand-800 dark:text-brand-200">Text to place</label>
          <input id="editor-place-text" type="text" value={draftText} maxLength={500} onChange={(event) => setDraftText(event.target.value)} className="input !bg-white !py-2" autoFocus />
          <span className="shrink-0 text-[11px] text-brand-700/80 dark:text-brand-200/80">Now click on the page where it should start.</span>
        </div>
      )}
      {imageError && <p className="mb-3 rounded-xl bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-700 dark:bg-rose-500/10 dark:text-rose-300" role="alert">{imageError}</p>}
      {activeTool !== 'select' && activeTool !== 'text' && (
        <p className="mb-3 rounded-xl bg-slate-100 px-3 py-2 text-xs font-medium text-slate-600 dark:bg-white/[0.05] dark:text-slate-300">
          {activeTool === 'line' ? 'Drag on the page to draw a straight line.' : 'Drag on the page to draw the shape. Short accidental clicks are ignored.'}
        </p>
      )}

      <PageStage
        file={file}
        page={page}
        onPageChange={(next) => { setPage(next); setSelectedId(null); setDraft(null); }}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onClick={() => { if (activeTool === 'select') setSelectedId(null); }}
        pointerEnabled={!disabled && activeTool !== 'select'}
        overlayStyle={{ cursor: activeTool === 'select' ? 'default' : 'crosshair' }}
      >
        {pageOps.map(renderOp)}
        {draft?.tool === 'line' && (
          <svg className="pointer-events-none absolute inset-0 h-full w-full overflow-visible" viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-hidden="true">
            <line x1={draft.x0 * 1000} y1={draft.y0 * 1000} x2={draft.x1 * 1000} y2={draft.y1 * 1000} stroke="#2563EB" strokeWidth={2} strokeDasharray="6 5" vectorEffect="non-scaling-stroke" />
          </svg>
        )}
        {draftBox && draft && (
          <div
            className={classNames('pointer-events-none absolute border-2 border-dashed border-brand-500 bg-brand-500/10', draft.tool === 'ellipse' && 'rounded-full')}
            style={{ left: `${draftBox.x * 100}%`, top: `${draftBox.y * 100}%`, width: `${draftBox.w * 100}%`, height: `${draftBox.h * 100}%` }}
          />
        )}
      </PageStage>

      {selected && (
        <div className="mt-4 rounded-2xl border border-slate-200/80 bg-slate-50/70 p-4 dark:border-white/[0.08] dark:bg-white/[0.025]">
          <div className="mb-3 flex items-center justify-between gap-3">
            <p className="text-xs font-bold uppercase tracking-[0.12em] text-slate-500 dark:text-slate-400">Selected {selected.type} · page {selected.page + 1}</p>
            <button type="button" onClick={() => removeOp(selected.id)} disabled={disabled} className="btn-danger !px-3 !py-1.5 !text-xs">
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" /> Delete
            </button>
          </div>
          {selected.type === 'text' && (
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <label htmlFor="editor-selected-text" className="label">Text</label>
                <textarea id="editor-selected-text" rows={2} value={selected.text || ''} maxLength={4000} onChange={(event) => updateSelected({ text: event.target.value })} className="input resize-y" />
              </div>
              <div>
                <label htmlFor="editor-font-size" className="label">Font size <span className="font-normal text-slate-400">({selected.fontSize || 16} pt)</span></label>
                <input id="editor-font-size" type="range" min={8} max={72} step={1} value={selected.fontSize || 16} onChange={(event) => updateSelected({ fontSize: Number(event.target.value) })} className="h-2 w-full cursor-pointer accent-brand-600" />
              </div>
              <div>
                <label htmlFor="editor-text-color" className="label">Text colour</label>
                <div className="flex items-center gap-2">
                  <input id="editor-text-color" type="color" value={selected.color || '#111827'} onChange={(event) => updateSelected({ color: event.target.value })} className="h-10 w-12 cursor-pointer rounded-xl border border-slate-200 bg-white p-1 dark:border-white/10 dark:bg-white/[0.04]" />
                  <button type="button" onClick={() => updateSelected({ bold: !selected.bold })} aria-pressed={Boolean(selected.bold)} className={classNames('btn-secondary !px-3 !py-2 !text-xs', selected.bold && '!border-brand-400 !text-brand-700 dark:!text-brand-200')}>
                    <strong>B</strong> Bold
                  </button>
                  <select aria-label="Text alignment" value={selected.align || 'left'} onChange={(event) => updateSelected({ align: event.target.value as EditOp['align'] })} className="input !w-auto !py-2">
                    <option value="left">Left</option>
                    <option value="center">Centre</option>
                    <option value="right">Right</option>
                  </select>
                </div>
              </div>
            </div>
          )}
          {(selected.type === 'rect' || selected.type === 'ellipse' || selected.type === 'highlight') && (
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label htmlFor="editor-shape-color" className="label">Colour</label>
                <input id="editor-shape-color" type="color" value={selected.color || '#2563EB'} onChange={(event) => updateSelected({ color: event.target.value })} className="h-10 w-full cursor-pointer rounded-xl border border-slate-200 bg-white p-1 dark:border-white/10 dark:bg-white/[0.04]" />
              </div>
              <div>
                <label htmlFor="editor-shape-opacity" className="label">Opacity <span className="font-normal text-slate-400">({Math.round((selected.opacity ?? 0.9) * 100)}%)</span></label>
                <input id="editor-shape-opacity" type="range" min={0.05} max={1} step={0.05} value={selected.opacity ?? 0.9} onChange={(event) => updateSelected({ opacity: Number(event.target.value) })} className="h-2 w-full cursor-pointer accent-brand-600" />
              </div>
              {selected.type !== 'highlight' && (
                <div>
                  <label htmlFor="editor-shape-stroke" className="label">Outline width <span className="font-normal text-slate-400">({selected.strokeWidth ?? 2} pt)</span></label>
                  <input id="editor-shape-stroke" type="range" min={0} max={16} step={0.5} value={selected.strokeWidth ?? 2} onChange={(event) => updateSelected({ strokeWidth: Number(event.target.value) })} className="h-2 w-full cursor-pointer accent-brand-600" />
                </div>
              )}
            </div>
          )}
          {selected.type === 'line' && (
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="editor-line-color" className="label">Line colour</label>
                <input id="editor-line-color" type="color" value={selected.color || '#DC2626'} onChange={(event) => updateSelected({ color: event.target.value })} className="h-10 w-full cursor-pointer rounded-xl border border-slate-200 bg-white p-1 dark:border-white/10 dark:bg-white/[0.04]" />
              </div>
              <div>
                <label htmlFor="editor-line-width" className="label">Line width <span className="font-normal text-slate-400">({selected.strokeWidth ?? 3} pt)</span></label>
                <input id="editor-line-width" type="range" min={0.5} max={16} step={0.5} value={selected.strokeWidth ?? 3} onChange={(event) => updateSelected({ strokeWidth: Number(event.target.value) })} className="h-2 w-full cursor-pointer accent-brand-600" />
              </div>
            </div>
          )}
          {selected.type === 'image' && <p className="text-xs text-slate-500 dark:text-slate-400">Images are placed centred on the page. Delete this image and add another to change its position or size.</p>}
        </div>
      )}

      <div className="mt-4 rounded-2xl border border-slate-200/80 bg-white p-4 dark:border-white/[0.08] dark:bg-white/[0.02]">
        <div className="flex items-center justify-between gap-3">
          <h3 className="text-xs font-bold uppercase tracking-[0.12em] text-slate-500 dark:text-slate-400">Edits in this document ({ops.length})</h3>
          <span className="text-[11px] text-slate-400">New layer over the original pages</span>
        </div>
        {ops.length === 0 ? (
          <p className="mt-2 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
            No edits yet. Pick a tool above: click to place text, or drag to draw a shape or highlight. You can edit each object&apos;s text, colour and size before applying.
          </p>
        ) : (
          <ul className="mt-3 max-h-44 space-y-1.5 overflow-y-auto pr-1 scrollbar-thin">
            {ops.map((op) => (
              <li key={op.id}>
                <div className={classNames('flex items-center gap-2 rounded-xl px-2.5 py-2 text-xs transition-colors', selectedId === op.id ? 'bg-brand-50 text-brand-800 dark:bg-brand-500/10 dark:text-brand-200' : 'hover:bg-slate-50 dark:hover:bg-white/[0.04]')}>
                  <button type="button" onClick={() => { setPage(op.page); setSelectedId(op.id); setActiveTool('select'); }} className="flex min-w-0 flex-1 items-center gap-2 text-left focus-visible:ring-2 focus-visible:ring-brand-500">
                    <span className="rounded-md bg-slate-100 px-1.5 py-0.5 text-[10px] font-bold text-slate-500 dark:bg-white/[0.07] dark:text-slate-300">p{op.page + 1}</span>
                    <span className="truncate font-semibold">{describeOp(op)}</span>
                  </button>
                  <button type="button" onClick={() => removeOp(op.id)} disabled={disabled} className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-slate-400 transition-colors hover:bg-rose-50 hover:text-rose-600 focus-visible:ring-2 focus-visible:ring-rose-500 dark:hover:bg-rose-500/10 dark:hover:text-rose-300" aria-label={`Delete ${describeOp(op)}`}>
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
