import { Link } from 'react-router-dom';
import { ArrowUpRight, CircleSlash2 } from 'lucide-react';
import type { ToolMeta } from '../lib/tools';
import { ACCENTS } from '../lib/theme';
import { classNames } from '../lib/utils';

interface ToolCardProps {
  tool: ToolMeta;
  available?: boolean;
  unavailableReason?: string;
  compact?: boolean;
}

export function ToolCard({ tool, available = true, unavailableReason = '', compact = false }: ToolCardProps) {
  const accent = ACCENTS[tool.accent] ?? ACCENTS.blue;
  const Icon = tool.icon;
  return (
    <Link
      to={`/tool/${tool.id}`}
      aria-label={`Open ${tool.name}${available ? '' : ' — engine unavailable'}`}
      className={classNames(
        'group relative flex h-full flex-col overflow-hidden rounded-3xl border border-slate-200/80 bg-white p-5 shadow-soft outline-none transition-all duration-300 hover:-translate-y-1 hover:shadow-lift focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-2 focus-visible:ring-offset-[#F6F8FC] dark:border-white/[0.08] dark:bg-[#0D1628] dark:focus-visible:ring-offset-[#070D1B]',
        accent.ring,
        compact ? 'sm:flex-row sm:items-center sm:gap-4 sm:p-4' : '',
      )}
    >
      <div
        className={classNames(
          'pointer-events-none absolute -right-10 -top-10 h-28 w-28 rounded-full bg-gradient-to-br opacity-0 blur-2xl transition-opacity duration-500 group-hover:opacity-25',
          accent.blob,
        )}
        aria-hidden="true"
      />
      <div className="flex items-start justify-between gap-3">
        <span className={classNames('inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl transition-transform duration-300 group-hover:scale-105', accent.tile)}>
          <Icon className="h-[22px] w-[22px]" strokeWidth={1.9} aria-hidden="true" />
        </span>
        {!available && (
          <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-1 text-[10px] font-bold uppercase tracking-wide text-amber-700 dark:bg-amber-400/10 dark:text-amber-300" title={unavailableReason}>
            <CircleSlash2 className="h-3 w-3" aria-hidden="true" /> Engine missing
          </span>
        )}
      </div>
      <div className={classNames('mt-4 flex-1', compact && 'sm:mt-0')}>
        <h3 className="text-[15px] font-bold tracking-[-0.01em] text-slate-900 transition-colors group-hover:text-brand-700 dark:text-white dark:group-hover:text-brand-300">
          {tool.name}
        </h3>
        <p className="mt-1.5 text-[13px] leading-relaxed text-slate-500 dark:text-slate-400">{tool.short}</p>
      </div>
      {!compact && (
        <div className="mt-5 flex items-center justify-between gap-2">
          <div className="flex flex-wrap gap-1">
            {tool.extensions.slice(0, 3).map((ext) => (
              <span key={ext} className="rounded-md bg-slate-100 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide text-slate-500 dark:bg-white/[0.06] dark:text-slate-400">
                {ext}
              </span>
            ))}
            {tool.extensions.length > 3 && <span className="px-1 py-0.5 text-[10px] font-bold text-slate-400">+{tool.extensions.length - 3}</span>}
          </div>
          <span className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-slate-200 text-slate-400 transition-all duration-300 group-hover:border-brand-500 group-hover:bg-brand-600 group-hover:text-white dark:border-white/10">
            <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
          </span>
        </div>
      )}
      {compact && (
        <span className="mt-3 inline-flex h-8 w-8 shrink-0 items-center justify-center self-end rounded-full border border-slate-200 text-slate-400 transition-all duration-300 group-hover:border-brand-500 group-hover:bg-brand-600 group-hover:text-white sm:mt-0 sm:self-center dark:border-white/10">
          <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
        </span>
      )}
    </Link>
  );
}
