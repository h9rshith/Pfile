import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, ArrowRight, Clock3, Download, FileArchive, History, RotateCcw, Trash2 } from 'lucide-react';
import { useCatalog } from '../context/CatalogContext';
import { apiUrl } from '../lib/api';
import { clearHistory, getHistory, type HistoryEntry } from '../lib/history';
import { ACCENTS } from '../lib/theme';
import { TOOLS_BY_ID } from '../lib/tools';
import { classNames, formatBytes, formatDuration, formatTime, pluralize } from '../lib/utils';

export function HistoryPage() {
  const catalog = useCatalog();
  const [entries, setEntries] = useState<HistoryEntry[]>(() => getHistory());
  const ttlMinutes = catalog.health?.limits.job_ttl_minutes ?? 60;

  useEffect(() => {
    document.title = 'Session history — Pfile';
    return () => { document.title = 'Pfile — Every file. Every format.'; };
  }, []);

  const handleClear = () => {
    clearHistory();
    setEntries([]);
  };

  return (
    <main className="section-pad py-10 sm:py-14">
      <div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
        <div>
          <span className="eyebrow"><History className="h-3.5 w-3.5" aria-hidden="true" /> This session only</span>
          <h1 className="mt-4 text-3xl font-extrabold tracking-[-0.035em] text-slate-900 sm:text-4xl dark:text-white">Conversion history</h1>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-slate-600 dark:text-slate-400">
            Every finished conversion from this browser session, with quick download links. History is cleared when you close the tab, and downloaded files expire after {ttlMinutes} minutes.
          </p>
        </div>
        {entries.length > 0 && (
          <button type="button" onClick={handleClear} className="btn-secondary shrink-0 self-start sm:self-auto">
            <Trash2 className="h-4 w-4" aria-hidden="true" /> Clear history
          </button>
        )}
      </div>

      {entries.length === 0 ? (
        <div className="mt-9 rounded-3xl border border-dashed border-slate-300 bg-white/60 px-6 py-16 text-center dark:border-white/15 dark:bg-white/[0.02]">
          <span className="mx-auto inline-flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-500 dark:bg-white/[0.06] dark:text-slate-300">
            <History className="h-7 w-7" aria-hidden="true" />
          </span>
          <h2 className="mt-5 text-xl font-extrabold tracking-[-0.025em] text-slate-900 dark:text-white">No conversions in this session yet</h2>
          <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-slate-500 dark:text-slate-400">
            Finish a conversion and it will appear here with download links. Nothing is stored on the server beyond the short file-expiry window.
          </p>
          <Link to="/#tools" className="btn-primary mt-6">
            Browse the toolkit <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      ) : (
        <ul className="mt-8 space-y-4">
          {entries.map((entry) => {
            const tool = TOOLS_BY_ID[entry.toolId];
            const accent = tool ? ACCENTS[tool.accent] ?? ACCENTS.blue : ACCENTS.slate;
            const Icon = tool?.icon ?? RotateCcw;
            return (
              <li key={entry.jobId} className="pfile-card p-5 sm:p-6">
                <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
                  <span className={classNames('inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl', accent.tile)}>
                    <Icon className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                      <h2 className="text-base font-bold text-slate-900 dark:text-white">{entry.toolName}</h2>
                      <span className="inline-flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
                        <Clock3 className="h-3.5 w-3.5" aria-hidden="true" /> {formatTime(entry.finishedAt)}
                        {entry.durationSeconds != null && <span>· {formatDuration(entry.durationSeconds)}</span>}
                      </span>
                    </div>
                    <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">
                      From: {entry.files.join(', ')}
                    </p>
                    <div className="mt-3.5 space-y-2">
                      {entry.outputs.map((output) => (
                        <div key={output.name} className="flex flex-col gap-2 rounded-xl border border-slate-200/80 bg-slate-50/70 px-3.5 py-2.5 sm:flex-row sm:items-center dark:border-white/[0.08] dark:bg-white/[0.025]">
                          <div className="min-w-0 flex-1">
                            <p className="truncate text-sm font-semibold text-slate-800 dark:text-slate-100">{output.name}</p>
                            <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">{formatBytes(output.size)}{output.description ? ` · ${output.description}` : ''}</p>
                          </div>
                          <a href={apiUrl(output.download_url)} download className="btn-secondary shrink-0 !py-1.5 !text-xs">
                            <Download className="h-3.5 w-3.5" aria-hidden="true" /> Download
                          </a>
                        </div>
                      ))}
                    </div>
                    <div className="mt-3.5 flex flex-wrap items-center gap-2.5">
                      {entry.zipUrl && entry.outputs.length > 1 && (
                        <a href={apiUrl(entry.zipUrl)} download className="btn-primary !py-2 !text-xs">
                          <FileArchive className="h-3.5 w-3.5" aria-hidden="true" /> Download all as ZIP
                        </a>
                      )}
                      <Link to={`/tool/${entry.toolId}`} className="btn-ghost !py-2 !text-xs">
                        <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" /> Open {entry.toolName} again
                      </Link>
                      {entry.warnings.filter((warning) => warning.severity !== 'info').length > 0 && (
                        <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-amber-700 dark:text-amber-300">
                          <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                          {pluralize(entry.warnings.filter((warning) => warning.severity !== 'info').length, 'fidelity note')}
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </main>
  );
}
