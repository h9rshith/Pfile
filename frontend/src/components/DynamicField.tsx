import { useId, useRef, useState, type ChangeEvent } from 'react';
import { ImagePlus, X } from 'lucide-react';
import type { FieldDef, FieldValue } from '../lib/tools';
import { classNames } from '../lib/utils';

interface DynamicFieldProps {
  field: FieldDef;
  value: FieldValue | undefined;
  onChange: (name: string, value: FieldValue) => void;
  disabled?: boolean;
}

function readAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error('read_failed'));
    reader.readAsDataURL(file);
  });
}

export async function imageToDataUrl(file: File, maxSide = 1200): Promise<string> {
  const source = await readAsDataUrl(file);
  const image = await new Promise<HTMLImageElement>((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error('invalid_image'));
    img.src = source;
  });
  const scale = Math.min(1, maxSide / Math.max(image.naturalWidth, image.naturalHeight));
  const width = Math.max(1, Math.round(image.naturalWidth * scale));
  const height = Math.max(1, Math.round(image.naturalHeight * scale));
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  if (!ctx) return source;
  ctx.drawImage(image, 0, 0, width, height);
  const keepAlpha = file.type === 'image/png' || file.type === 'image/webp';
  return keepAlpha ? canvas.toDataURL('image/png') : canvas.toDataURL('image/jpeg', 0.88);
}

export function DynamicField({ field, value, onChange, disabled = false }: DynamicFieldProps) {
  const id = useId();
  const inputId = `${id}-${field.name}`;
  const helpId = field.help ? `${inputId}-help` : undefined;
  const fileRef = useRef<HTMLInputElement>(null);
  const [imageError, setImageError] = useState('');

  if (field.type === 'toggle') {
    const checked = Boolean(value);
    return (
      <div>
        <button
          type="button"
          id={inputId}
          role="switch"
          aria-checked={checked}
          disabled={disabled}
          onClick={() => onChange(field.name, !checked)}
          className="flex w-full items-start justify-between gap-4 rounded-xl text-left focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-2 focus-visible:ring-offset-white disabled:opacity-50 dark:focus-visible:ring-offset-[#0D1628]"
        >
          <span>
            <span className="block text-[13px] font-semibold leading-snug text-slate-700 dark:text-slate-200">{field.label}</span>
            {field.help && <span id={helpId} className="help mt-0.5 block">{field.help}</span>}
          </span>
          <span
            className={classNames(
              'relative mt-0.5 inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors duration-200',
              checked ? 'bg-brand-600' : 'bg-slate-300 dark:bg-white/15',
            )}
            aria-hidden="true"
          >
            <span className={classNames('inline-block rounded-full bg-white shadow transition-transform duration-200', checked ? 'translate-x-[22px]' : 'translate-x-[4px]')} style={{ height: 18, width: 18 }} />
          </span>
        </button>
      </div>
    );
  }

  if (field.type === 'image') {
    const preview = typeof value === 'string' ? value : '';
    return (
      <div>
        <span className="label">{field.label}</span>
        <input
          ref={fileRef}
          id={inputId}
          type="file"
          accept="image/png,image/jpeg,image/webp"
          className="sr-only"
          disabled={disabled}
          onChange={async (event: ChangeEvent<HTMLInputElement>) => {
            const file = event.target.files?.[0];
            event.target.value = '';
            if (!file) return;
            setImageError('');
            if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
              setImageError('Choose a PNG, JPG or WebP image.');
              return;
            }
            try {
              const data = await imageToDataUrl(file, field.name === 'image' ? 1200 : 1400);
              onChange(field.name, data);
            } catch {
              setImageError('This image could not be read. Try another file.');
            }
          }}
        />
        {preview ? (
          <div className="flex items-center gap-3 rounded-2xl border border-slate-200 bg-slate-50 p-3 dark:border-white/10 dark:bg-white/[0.03]">
            <img src={preview} alt="Selected watermark image" className="h-16 w-24 rounded-lg border border-slate-200 bg-white object-contain dark:border-white/10" />
            <div className="min-w-0 flex-1">
              <p className="text-xs font-semibold text-slate-700 dark:text-slate-200">Image ready</p>
              <button
                type="button"
                onClick={() => fileRef.current?.click()}
                disabled={disabled}
                className="mt-1 text-xs font-semibold text-brand-600 underline decoration-brand-300 underline-offset-2 hover:text-brand-700 disabled:opacity-50 dark:text-brand-300"
              >
                Replace
              </button>
            </div>
            <button
              type="button"
              onClick={() => onChange(field.name, '')}
              disabled={disabled}
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 hover:bg-rose-50 hover:text-rose-600 focus-visible:ring-2 focus-visible:ring-rose-500 dark:text-slate-400 dark:hover:bg-rose-500/10 dark:hover:text-rose-300"
              aria-label="Remove image"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => fileRef.current?.click()}
            disabled={disabled}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-dashed border-slate-300 bg-slate-50/60 px-3.5 py-2.5 text-sm font-semibold text-slate-600 transition hover:border-brand-400 hover:bg-brand-50/60 hover:text-brand-700 focus-visible:ring-2 focus-visible:ring-brand-500 disabled:opacity-50 dark:border-white/15 dark:bg-white/[0.02] dark:text-slate-300 dark:hover:border-brand-400/50 dark:hover:bg-brand-500/[0.07]"
          >
            <ImagePlus className="h-4 w-4" aria-hidden="true" /> Choose an image
          </button>
        )}
        {imageError && <p className="mt-1.5 text-xs font-medium text-rose-600 dark:text-rose-300" role="alert">{imageError}</p>}
        {field.help && <p className="help">{field.help}</p>}
      </div>
    );
  }

  const common = {
    id: inputId,
    disabled,
    'aria-describedby': helpId,
    'aria-required': field.required || undefined,
  } as const;

  return (
    <div>
      <label htmlFor={inputId} className="label">
        {field.label}
        {field.required && <span className="ml-1 text-rose-500" aria-hidden="true">*</span>}
      </label>

      {field.type === 'select' && (
        <div className="relative">
          <select
            {...common}
            value={String(value ?? field.defaultValue)}
            onChange={(event) => onChange(field.name, event.target.value)}
            className="input appearance-none pr-9"
          >
            {(field.options || []).map((option) => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </select>
          <svg viewBox="0 0 20 20" className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
            <path d="m5 7.5 5 5 5-5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </div>
      )}

      {field.type === 'textarea' && (
        <textarea
          {...common}
          rows={3}
          value={String(value ?? '')}
          placeholder={field.placeholder}
          onChange={(event) => onChange(field.name, event.target.value)}
          className="input resize-y"
        />
      )}

      {(field.type === 'text' || field.type === 'password') && (
        <input
          {...common}
          type={field.type === 'password' ? 'password' : 'text'}
          value={String(value ?? '')}
          placeholder={field.placeholder}
          autoComplete={field.type === 'password' ? 'new-password' : 'off'}
          spellCheck={field.type === 'text'}
          onChange={(event) => onChange(field.name, event.target.value)}
          className="input"
        />
      )}

      {field.type === 'number' && (
        <div className="relative">
          <input
            {...common}
            type="number"
            inputMode="decimal"
            value={String(value ?? '')}
            min={field.min}
            max={field.max}
            step={field.step ?? 1}
            onChange={(event) => {
              const raw = event.target.value;
              onChange(field.name, raw === '' ? '' : Number(raw));
            }}
            className={classNames('input', field.suffix && 'pr-12')}
          />
          {field.suffix && <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-xs font-semibold text-slate-400">{field.suffix}</span>}
        </div>
      )}

      {field.type === 'range' && (
        <div>
          <div className="flex items-center gap-3">
            <input
              {...common}
              type="range"
              min={field.min}
              max={field.max}
              step={field.step ?? 1}
              value={Number(value ?? field.defaultValue)}
              onChange={(event) => onChange(field.name, Number(event.target.value))}
              className="h-2 w-full cursor-pointer appearance-none rounded-full bg-slate-200 accent-brand-600 dark:bg-white/10"
            />
            <span className="min-w-[52px] rounded-lg bg-slate-100 px-2 py-1 text-center text-xs font-bold tabular-nums text-slate-700 dark:bg-white/[0.07] dark:text-slate-200">
              {field.step && field.step < 1 ? Number(value ?? field.defaultValue).toFixed(2) : Number(value ?? field.defaultValue)}
            </span>
          </div>
        </div>
      )}

      {field.type === 'color' && (
        <div className="flex items-center gap-2.5">
          <input
            type="color"
            disabled={disabled}
            value={/^#[0-9a-fA-F]{6}$/.test(String(value ?? '')) ? String(value) : '#2563EB'}
            onChange={(event) => onChange(field.name, event.target.value.toUpperCase())}
            className="h-10 w-12 cursor-pointer rounded-xl border border-slate-200 bg-white p-1 focus-visible:ring-2 focus-visible:ring-brand-500 disabled:opacity-50 dark:border-white/10 dark:bg-white/[0.04]"
            aria-label={`${field.label} colour picker`}
          />
          <input
            {...common}
            type="text"
            value={String(value ?? '')}
            maxLength={7}
            onChange={(event) => onChange(field.name, event.target.value)}
            className="input font-mono uppercase"
          />
        </div>
      )}

      {field.help && <p id={helpId} className="help">{field.help}</p>}
    </div>
  );
}
