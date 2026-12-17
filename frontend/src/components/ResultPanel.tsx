import { AlertTriangle, ArrowRight, Check, CheckCircle2, Clock3, Download, FileArchive, FileCheck2, FileImage, FileSpreadsheet, FileText, FileType, History, Info, Presentation, RotateCcw, Settings2 } from 'lucide-react';
import type { Job, JobOutput } from '../lib/api';
import { apiUrl } from '../lib/api';
import { classNames, formatBytes, formatDuration } from '../lib/utils';

interface ResultPanelProps {
  job: Job;
  ttlMinutes?: number;
  onConvertAnother: () => void;
  onChangeSettings: () => void;
  onGoHistory: () => void;
}

const SUMMARY_LABELS: Record<string, string> = {
  pages: 'Pages', slides: 'Slides', tables: 'Tables', images: 'Images', engine: 'Engine',
  files_converted: 'Files converted', pages_total: 'Total pages', pages_processed: 'Pages processed',
  languages: 'OCR languages', characters_recognised: 'Characters recognised', characters: 'Characters',
  words: 'Words', paragraphs: 'Paragraphs', sheets: 'Sheets', tables_truncated: 'Tables trimmed',
  visual_page_fallbacks: 'Picture-only pages', editable_text_lines: 'Editable text lines',
  text_lines: 'Editable text lines', visual_fallbacks: 'Picture-only pages', formatted_page_fallbacks: 'Formatted pages',
  output_size: 'Output size', original_size: 'Original size', saved_percent: 'Size saved', saved_bytes: 'Bytes saved',
  level: 'Compression level', pdfa_level: 'Archival format', visual_similarity: 'Visual similarity',
  pdfa_marker: 'PDF/A marker', dpi: 'Resolution (DPI)', format: 'Format', quality: 'Quality',
  grayscale: 'Grayscale', identical: 'Identical', changed_pages: 'Changed pages', added_pages: 'Added pages',
  removed_pages: 'Removed pages', average_change_percent: 'Average change', unchanged_pages: 'Unchanged pages',
  extracted: 'Pages extracted', removed: 'Pages removed', output_pages: 'Output pages', pages_rotated: 'Pages rotated',
  angle: 'Angle', numbered_pages: 'Pages numbered', start: 'Starts at', edits_applied: 'Edits applied',
  signatures: 'Signatures placed', pages_recovered: 'Pages recovered', pages_missing: 'Pages lost',
  repaired_structure: 'Structure rebuilt', encrypted: 'Encryption', allow_print: 'Printing allowed',
  allow_copy: 'Copying allowed', was_encrypted: 'Was encrypted', packaged: 'Delivery', extracted_value: 'Text extracted',
  table_rows: 'Table rows', table_cells: 'Table cells', empty_pages: 'Empty pages', ocr_languages: 'OCR languages',
  text_rows: 'Text rows', scanned_pages: 'Scanned pages', page_size: 'Page size', orientation: 'Orientation',
  margin_mm: 'Margin (mm)', page_count: 'Pages', words_extracted: 'Words extracted', source_files: 'Source files',
  transformations: 'Transformations', total_pages: 'Pages', pages_rotated_count: 'Pages rotated', slide_size: 'Slide size',
  slide_size_inches: 'Slide size (in)', size_px: 'Image size (px)', aspect_ratio: 'Aspect ratio',
};

function formatSummaryValue(key: string, value: unknown): string {
  if (value == null) return '';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (typeof value === 'number') {
    if (key === 'visual_similarity') return `${(value * 100).toFixed(1)}%`;
    if (key === 'saved_percent' || key === 'average_change_percent') return `${value}%`;
    if (key === 'output_size' || key === 'original_size' || key === 'saved_bytes') return formatBytes(value);
    return Number.isInteger(value) ? value.toLocaleString() : value.toFixed(2);
  }
  if (Array.isArray(value)) {
    if (value.length === 0) return 'None';
    return value.map((item) => (typeof item === 'object' && item !== null ? Object.values(item).join('→') : String(item))).join(', ');
  }
  if (typeof value === 'string') return value.replace(/_/g, ' ');
  return '';
}

function OutputIcon({ file }: { file: JobOutput }) {
  const name = file.name.toLowerCase();
  if (name.endsWith('.zip')) return <FileArchive className="h-5 w-5" aria-hidden="true" />;
  if (name.endsWith('.pdf')) return <FileCheck2 className="h-5 w-5" aria-hidden="true" />;
  if (/\.(jpe?g|png|webp)$/.test(name)) return <FileImage className="h-5 w-5" aria-hidden="true" />;
  if (/\.(xlsx?|ods|csv)$/.test(name)) return <FileSpreadsheet className="h-5 w-5" aria-hidden="true" />;
  if (/\.(pptx?|odp)$/.test(name)) return <Presentation className="h-5 w-5" aria-hidden="true" />;
  if (name.endsWith('.txt') || name.endsWith('.html')) return <FileType className="h-5 w-5" aria-hidden="true" />;
  return <FileText className="h-5 w-5" aria-hidden="true" />;
}

export function ResultPanel({ job, ttlMinutes = 60, onConvertAnother, onChangeSettings, onGoHistory }: ResultPanelProps) {
  const hasZip = Boolean(job.zip_url) && job.outputs.length > 1;
  const entries = Object.entries(job.summary || {})
    .filter(([key, value]) => key in SUMMARY_LABELS && value != null && (typeof value !== 'object' || Array.isArray(value)))
    .map(([key, value]) => ({ key, label: SUMMARY_LABELS[key], text: formatSummaryValue(key, value) }))
    .filter((item) => item.text !== '')
    .slice(0, 12);

  return (
    <div className="space-y-4">
      <section className="relative overflow-hidden rounded-3xl border border-emerald-200/80 bg-gradient-to-br from-emerald-50 via-white to-white p-5 shadow-soft sm:p-7 dark:border-emerald-400/20 dark:from-emerald-400/[0.08] dark:via-[#0D1628] dark:to-[#0D1628]">
        <div className="pointer-events-none absolute -right-16 -top-16 h-52 w-52 rounded-full bg-emerald-400/20 blur-3xl" aria-hidden="true" />
        <div className="relative flex flex-col gap-5 sm:flex-row sm:items-start">
          <span className="inline-flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-emerald-500 text-white shadow-[0_14px_30px_-12px_rgba(16,185,129,0.8)]">
            <CheckCircle2 className="h-7 w-7" aria-hidden="true" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-emerald-700 dark:text-emerald-300">Conversion complete</p>
            <h2 className="mt-1 text-2xl font-extrabold tracking-[-0.03em] text-slate-900 dark:text-white">
              {job.outputs.length === 1 ? 'Your file is ready' : `Your ${job.outputs.length} files are ready`}
            </h2>
            <p className="mt-1.5 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
              {job.outputs.length === 1 ? job.outputs[0].description || 'The converted file is ready to download.' : 'Download files one by one below, or grab everything in a single ZIP.'}
              {job.duration_seconds != null ? <span className="text-slate-500 dark:text-slate-400"> · finished in {formatDuration(job.duration_seconds)}</span> : null}
            </p>
            <div className="mt-4 flex flex-wrap gap-2.5">
              {hasZip ? (
                <a href={apiUrl(job.zip_url as string)} className="btn-primary" download>
                  <Download className="h-4 w-4" aria-hidden="true" /> Download all as ZIP
                </a>
              ) : job.outputs[0] ? (
                <a href={apiUrl(job.outputs[0].download_url)} className="btn-primary" download>
                  <Download className="h-4 w-4" aria-hidden="true" /> Download {job.outputs[0].name}
                </a>
              ) : null}
              <button type="button" onClick={onChangeSettings} className="btn-secondary">
                <Settings2 className="h-4 w-4" aria-hidden="true" /> Change settings
              </button>
            </div>
          </div>
        </div>
      </section>

      <section className="pfile-panel p-5 sm:p-6" aria-label="Converted files">
        <div className="mb-3 flex items-center justify-between gap-3">
          <h3 className="text-sm font-bold text-slate-900 dark:text-white">Converted files</h3>
          <span className="inline-flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
            <Clock3 className="h-3.5 w-3.5" aria-hidden="true" /> Available for {ttlMinutes} minutes
          </span>
        </div>
        <ul className="space-y-2.5">
          {job.outputs.map((output) => (
            <li key={output.id} className="flex flex-col gap-3 rounded-2xl border border-slate-200/80 bg-slate-50/60 p-3.5 sm:flex-row sm:items-center dark:border-white/[0.08] dark:bg-white/[0.025]">
              <span className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-white text-brand-600 shadow-sm ring-1 ring-slate-200/70 dark:bg-white/[0.05] dark:text-brand-300 dark:ring-white/10">
                <OutputIcon file={output} />
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-bold text-slate-900 dark:text-white" title={output.name}>{output.name}</p>
                <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                  {formatBytes(output.size)}{output.description ? ` · ${output.description}` : ''}
                </p>
              </div>
              <a href={apiUrl(output.download_url)} download className="btn-secondary shrink-0 !py-2">
                <Download className="h-4 w-4" aria-hidden="true" /> Download
              </a>
            </li>
          ))}
        </ul>
      </section>

      {entries.length > 0 && (
        <section className="pfile-panel p-5 sm:p-6" aria-label="Conversion summary">
          <h3 className="text-sm font-bold text-slate-900 dark:text-white">What Pfile did</h3>
          <dl className="mt-3.5 grid grid-cols-2 gap-2.5 sm:grid-cols-3">
            {entries.map((item) => (
              <div key={item.key} className="rounded-xl border border-slate-200/70 bg-slate-50/70 px-3 py-2.5 dark:border-white/[0.07] dark:bg-white/[0.025]">
                <dt className="text-[10px] font-bold uppercase tracking-[0.12em] text-slate-500 dark:text-slate-400">{item.label}</dt>
                <dd className="mt-1 break-words text-[13px] font-bold text-slate-800 dark:text-slate-100">{item.text}</dd>
              </div>
            ))}
          </dl>
        </section>
      )}

      {job.warnings.length > 0 && (
        <section className="space-y-2.5" aria-label="Conversion notes and warnings">
          {job.warnings.map((warning, index) => {
            const isInfo = warning.severity === 'info';
            return (
              <div
                key={`${warning.code}-${index}`}
                className={classNames(
                  'flex items-start gap-3 rounded-2xl border px-4 py-3.5 text-[13px] leading-relaxed',
                  isInfo
                    ? 'border-sky-200/80 bg-sky-50/70 text-sky-900 dark:border-sky-400/20 dark:bg-sky-400/[0.07] dark:text-sky-100'
                    : 'border-amber-200/80 bg-amber-50/80 text-amber-950 dark:border-amber-400/20 dark:bg-amber-400/[0.08] dark:text-amber-100',
                )}
                role="note"
              >
                {isInfo ? <Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" /> : <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />}
                <div>
                  <p className="font-bold">{isInfo ? 'Good to know' : 'Fidelity note'}</p>
                  <p className="mt-0.5 opacity-90">{warning.message}</p>
                </div>
              </div>
            );
          })}
        </section>
      )}

      <section className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200/80 bg-white/70 p-4 dark:border-white/[0.08] dark:bg-white/[0.02]">
        <button type="button" onClick={onConvertAnother} className="btn-secondary">
          <RotateCcw className="h-4 w-4" aria-hidden="true" /> Convert another file
        </button>
        <button type="button" onClick={onGoHistory} className="btn-ghost">
          <History className="h-4 w-4" aria-hidden="true" /> View session history <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </button>
        <span className="ml-auto inline-flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
          <Check className="h-3.5 w-3.5 text-emerald-500" aria-hidden="true" /> Saved to this session&apos;s history
        </span>
      </section>
    </div>
  );
}
