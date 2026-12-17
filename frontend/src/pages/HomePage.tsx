import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion, useReducedMotion } from 'framer-motion';
import {
  AlertTriangle,
  ArrowRight,
  Check,
  Clock3,
  Download,
  FileCheck2,
  FileSpreadsheet,
  FileText,
  Layers,
  Lock,
  Presentation,
  Search,
  ShieldCheck,
  Sparkles,
  X,
  Zap,
} from 'lucide-react';
import { ToolCard } from '../components/ToolCard';
import { useCatalog } from '../context/CatalogContext';
import { getRecentTools } from '../lib/history';
import { ACCENTS } from '../lib/theme';
import { CATEGORIES, TOOLS, type ToolCategory, type ToolMeta } from '../lib/tools';
import { classNames } from '../lib/utils';

const POPULAR_IDS = ['merge-pdf', 'compress-pdf', 'pdf-to-word', 'word-to-pdf', 'pdf-to-jpg', 'ocr-pdf', 'pdf-to-powerpoint', 'excel-to-pdf'];
const HERO_CHIPS = ['pdf-to-word', 'compress-pdf', 'merge-pdf'];

const FEATURES = [
  {
    icon: Layers,
    accent: 'blue' as const,
    title: 'Fidelity-first engines',
    body: 'LibreOffice lays out Office files. MuPDF reconstructs PDFs. Ghostscript writes PDF/A and compresses. Tesseract adds searchable OCR text. Pfile picks the right engine for each job instead of flattening everything to text.',
  },
  {
    icon: ShieldCheck,
    accent: 'emerald' as const,
    title: 'Private by design',
    body: 'Every file is checked by its real signature, stored under a random name in a private job folder, and deleted automatically. Passwords are never logged or kept. Nothing is shared, sold or used for training.',
  },
  {
    icon: AlertTriangle,
    accent: 'amber' as const,
    title: 'Honest about limits',
    body: 'Some formats cannot keep every layout detail. Pfile detects missing fonts, validates outputs, compares visual similarity and tells you plainly when a conversion is structural or best-effort. No silent surprises.',
  },
  {
    icon: Zap,
    accent: 'violet' as const,
    title: 'Built for real batches',
    body: 'Upload up to 50 files, reorder them, convert in the background, follow real worker progress and download everything as a ZIP. Busy jobs wait in a queue instead of freezing the interface.',
  },
];

export function HomePage() {
  const reduceMotion = useReducedMotion();
  const { tools: serverTools, status } = useCatalog();
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState<'all' | ToolCategory>('all');
  const [showAll, setShowAll] = useState(false);
  const searchRef = useRef<HTMLInputElement>(null);
  const toolsRef = useRef<HTMLDivElement>(null);
  const recentIds = useMemo(() => getRecentTools(), []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== '/' || event.metaKey || event.ctrlKey || event.altKey) return;
      const target = event.target as HTMLElement | null;
      if (target && (/^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName) || target.isContentEditable)) return;
      event.preventDefault();
      searchRef.current?.focus();
      searchRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return TOOLS.filter((tool) => {
      const inCategory = category === 'all' || tool.category === category;
      if (!inCategory) return false;
      if (!needle) return true;
      const haystack = `${tool.name} ${tool.short} ${tool.description} ${tool.id} ${tool.extensions.join(' ')}`.toLowerCase();
      return needle.split(/\s+/).every((word) => haystack.includes(word));
    });
  }, [query, category]);

  const isDefaultView = category === 'all' && !query.trim();
  const visibleTools = isDefaultView && !showAll ? filtered.slice(0, 12) : filtered;
  const popularTools = POPULAR_IDS.map((id) => TOOLS.find((tool) => tool.id === id)).filter(Boolean) as ToolMeta[];
  const recentTools = recentIds.map((id) => TOOLS.find((tool) => tool.id === id)).filter(Boolean) as ToolMeta[];
  const availableCount = status === 'ready' ? TOOLS.filter((tool) => serverTools[tool.id]?.available !== false).length : TOOLS.length;

  const jumpToTools = (nextQuery: string) => {
    setQuery(nextQuery);
    setCategory('all');
    window.setTimeout(() => toolsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 40);
  };

  const fade = reduceMotion ? {} : { initial: { opacity: 0, y: 18 }, animate: { opacity: 1, y: 0 } };

  return (
    <main>
      {/* ── Hero ─────────────────────────────────────────────────────────── */}
      <section className="relative overflow-hidden">
        <div className="pointer-events-none absolute inset-0 dot-grid [mask-image:linear-gradient(to_bottom,black_20%,transparent_92%)]" aria-hidden="true" />
        <div className="pointer-events-none absolute -left-32 -top-40 h-[460px] w-[460px] rounded-full bg-brand-400/20 blur-[120px] dark:bg-brand-500/20" aria-hidden="true" />
        <div className="pointer-events-none absolute -right-28 top-10 h-[420px] w-[420px] rounded-full bg-cyan-300/25 blur-[120px] dark:bg-cyan-500/10" aria-hidden="true" />
        <div className="section-pad relative grid items-center gap-12 pb-16 pt-12 sm:pt-16 lg:grid-cols-[1.06fr_0.94fr] lg:gap-8 lg:pb-24 lg:pt-20">
          <motion.div {...fade} transition={{ duration: 0.6, ease: [0.22, 1, 0.36, 1] }}>
            <span className="eyebrow">
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              {TOOLS.length} precision tools · one workspace
            </span>
            <h1 className="mt-6 text-balance text-[2.65rem] font-extrabold leading-[1.04] tracking-[-0.045em] text-slate-900 sm:text-6xl lg:text-[4.35rem] dark:text-white">
              Every file. Every format.
              <span className="mt-1 block font-serif text-[1.14em] font-normal italic leading-[1.02] tracking-[-0.02em] text-gradient">
                One powerful workspace.
              </span>
            </h1>
            <p className="mt-6 max-w-xl text-[15px] leading-relaxed text-slate-600 sm:text-base dark:text-slate-300">
              Convert, compress, edit, sign and organise documents without giving up their formatting. Pfile runs real layout and rendering engines, checks for missing fonts, and tells you when fidelity cannot be guaranteed.
            </p>

            <div className="relative mt-8 max-w-xl">
              <label htmlFor="hero-search" className="sr-only">Search conversion tools</label>
              <div className="group flex items-center gap-3 rounded-2xl border border-slate-200/90 bg-white p-2 pl-4 shadow-lift transition-all focus-within:border-brand-400 focus-within:ring-4 focus-within:ring-brand-500/10 dark:border-white/10 dark:bg-[#0D1628]">
                <Search className="h-5 w-5 shrink-0 text-slate-400 transition-colors group-focus-within:text-brand-500" aria-hidden="true" />
                <input
                  ref={searchRef}
                  id="hero-search"
                  type="search"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder="Search 37 tools — try “PDF to Word” or “compress”"
                  className="min-w-0 flex-1 bg-transparent py-2 text-sm font-medium text-slate-900 outline-none placeholder:text-slate-400 dark:text-white dark:placeholder:text-slate-500"
                  autoComplete="off"
                  spellCheck={false}
                />
                {query ? (
                  <button
                    type="button"
                    onClick={() => { setQuery(''); searchRef.current?.focus(); }}
                    className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 focus-visible:ring-2 focus-visible:ring-brand-500 dark:hover:bg-white/10 dark:hover:text-white"
                    aria-label="Clear search"
                  >
                    <X className="h-4 w-4" aria-hidden="true" />
                  </button>
                ) : (
                  <kbd className="mr-2 hidden shrink-0 rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-[10px] font-bold text-slate-400 sm:inline-block dark:border-white/10 dark:bg-white/[0.04]">/</kbd>
                )}
                <button
                  type="button"
                  onClick={() => { setCategory('all'); toolsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }); if (!query) searchRef.current?.focus(); }}
                  className="btn-primary hidden shrink-0 !rounded-xl !px-4 !py-2.5 sm:inline-flex"
                >
                  Find a tool
                </button>
              </div>
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-2">
              <span className="text-xs font-semibold text-slate-500 dark:text-slate-400">Popular:</span>
              {HERO_CHIPS.map((id) => {
                const tool = TOOLS.find((item) => item.id === id);
                if (!tool) return null;
                return (
                  <button key={id} type="button" onClick={() => jumpToTools(tool.name)} className="chip transition-all hover:border-brand-300 hover:text-brand-700 dark:hover:border-brand-400/40 dark:hover:text-brand-200">
                    {tool.name} <ArrowRight className="h-3 w-3" aria-hidden="true" />
                  </button>
                );
              })}
            </div>

            <dl className="mt-9 flex flex-wrap gap-x-8 gap-y-4 border-t border-slate-200/80 pt-6 dark:border-white/[0.08]">
              {[
                { value: `${availableCount}`, label: 'working tools' },
                { value: '4', label: 'layout & render engines' },
                { value: 'Auto', label: 'temporary file deletion' },
                { value: '0', label: 'watermarks added' },
              ].map((stat) => (
                <div key={stat.label}>
                  <dt className="text-2xl font-extrabold tracking-[-0.04em] text-slate-900 dark:text-white">{stat.value}</dt>
                  <dd className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">{stat.label}</dd>
                </div>
              ))}
            </dl>
          </motion.div>

          {/* Hero visual: a document moving from PDF to editable formats */}
          <motion.div
            {...(reduceMotion ? {} : { initial: { opacity: 0, scale: 0.96, y: 20 }, animate: { opacity: 1, scale: 1, y: 0 } })}
            transition={{ duration: 0.7, delay: 0.12, ease: [0.22, 1, 0.36, 1] }}
            className="relative mx-auto w-full max-w-[540px]"
            aria-hidden="true"
          >
            <div className="relative aspect-[1.06/1] w-full">
              <div className="absolute inset-x-10 bottom-8 top-10 rotate-[5deg] rounded-[2.75rem] bg-gradient-to-br from-brand-600 via-indigo-500 to-cyan-400 opacity-95 shadow-[0_40px_90px_-30px_rgba(47,107,255,0.7)]" />
              <div className="absolute inset-x-14 bottom-12 top-6 -rotate-[4deg] rounded-[2.5rem] border border-white/50 bg-white/70 backdrop-blur-xl dark:border-white/10 dark:bg-white/[0.06]" />

              <div className="absolute left-1/2 top-[47%] w-[74%] -translate-x-1/2 -translate-y-1/2 rounded-[1.9rem] border border-slate-200/80 bg-white p-5 shadow-[0_36px_80px_-28px_rgba(15,23,42,0.45)] sm:p-6 dark:border-white/10 dark:bg-[#0D1628]">
                <div className="flex items-center gap-3">
                  <span className="inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-rose-50 text-rose-600 dark:bg-rose-500/10 dark:text-rose-300">
                    <FileText className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-bold text-slate-900 dark:text-white">Quarterly-Report.pdf</p>
                    <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">12 pages · 2.4 MB</p>
                  </div>
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-1 text-[10px] font-bold text-emerald-700 dark:bg-emerald-400/10 dark:text-emerald-300">
                    <Check className="h-3 w-3" aria-hidden="true" /> Done
                  </span>
                </div>

                <div className="my-4 flex items-center gap-2.5">
                  <span className="h-px flex-1 bg-slate-200 dark:bg-white/10" />
                  <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-brand-600 text-white shadow-[0_8px_20px_-8px_rgba(47,107,255,0.9)]">
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <span className="h-px flex-1 bg-slate-200 dark:bg-white/10" />
                </div>

                <div className="grid grid-cols-3 gap-2.5">
                  {[
                    { label: 'Word', target: 'report.docx', icon: FileText, tone: 'bg-blue-50 text-blue-600 dark:bg-blue-500/10 dark:text-blue-300' },
                    { label: 'Slides', target: 'report.pptx', icon: Presentation, tone: 'bg-amber-50 text-amber-600 dark:bg-amber-500/10 dark:text-amber-300' },
                    { label: 'Excel', target: 'report.xlsx', icon: FileSpreadsheet, tone: 'bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10 dark:text-emerald-300' },
                  ].map((item) => {
                    const Icon = item.icon;
                    return (
                      <div key={item.label} className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-2.5 dark:border-white/[0.07] dark:bg-white/[0.03]">
                        <span className={classNames('inline-flex h-8 w-8 items-center justify-center rounded-lg', item.tone)}>
                          <Icon className="h-4 w-4" aria-hidden="true" />
                        </span>
                        <p className="mt-2 text-[11px] font-bold text-slate-800 dark:text-slate-100">{item.label}</p>
                        <p className="truncate text-[10px] text-slate-500 dark:text-slate-400">{item.target}</p>
                      </div>
                    );
                  })}
                </div>

                <div className="mt-4 space-y-1.5">
                  <div className="h-2 w-full rounded-full bg-slate-100 dark:bg-white/[0.07]" />
                  <div className="h-2 w-[86%] rounded-full bg-slate-100 dark:bg-white/[0.07]" />
                  <div className="h-2 w-[62%] rounded-full bg-slate-100 dark:bg-white/[0.07]" />
                </div>
              </div>

              <div className="absolute left-0 top-5 flex -rotate-3 items-center gap-2.5 rounded-2xl border border-slate-200/80 bg-white px-3.5 py-2.5 shadow-lift animate-float-slow dark:border-white/10 dark:bg-[#111C31]">
                <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-amber-50 text-amber-600 dark:bg-amber-500/10 dark:text-amber-300">
                  <Presentation className="h-4 w-4" aria-hidden="true" />
                </span>
                <div>
                  <p className="text-xs font-bold text-slate-900 dark:text-white">deck.pptx</p>
                  <p className="text-[10px] text-slate-500 dark:text-slate-400">Slide size kept · 16:9</p>
                </div>
              </div>

              <div className="absolute bottom-4 right-0 flex rotate-2 items-center gap-2.5 rounded-2xl border border-slate-200/80 bg-white px-3.5 py-2.5 shadow-lift animate-float-slow [animation-delay:1.2s] dark:border-white/10 dark:bg-[#111C31]">
                <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10 dark:text-emerald-300">
                  <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                </span>
                <div>
                  <p className="text-xs font-bold text-slate-900 dark:text-white">Private & temporary</p>
                  <p className="text-[10px] text-slate-500 dark:text-slate-400">Files auto-deleted</p>
                </div>
              </div>

              <div className="absolute right-2 top-14 flex -rotate-2 items-center gap-2 rounded-2xl border border-slate-200/80 bg-white px-3 py-2 shadow-lift animate-float-slow [animation-delay:0.6s] dark:border-white/10 dark:bg-[#111C31]">
                <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-blue-50 text-blue-600 dark:bg-blue-500/10 dark:text-blue-300">
                  <FileSpreadsheet className="h-4 w-4" aria-hidden="true" />
                </span>
                <div>
                  <p className="text-xs font-bold text-slate-900 dark:text-white">sales.xlsx</p>
                  <p className="text-[10px] text-slate-500 dark:text-slate-400">Tables rebuilt</p>
                </div>
              </div>
            </div>
          </motion.div>
        </div>
      </section>

      {/* ── Tool explorer ────────────────────────────────────────────────── */}
      <section id="tools" ref={toolsRef} className="scroll-mt-24 py-14 sm:py-20">
        <div className="section-pad">
          <div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
            <div>
              <span className="eyebrow">Tool explorer</span>
              <h2 className="mt-4 text-3xl font-extrabold tracking-[-0.035em] text-slate-900 sm:text-4xl dark:text-white">Your complete document toolkit</h2>
              <p className="mt-2.5 max-w-2xl text-sm leading-relaxed text-slate-600 sm:text-[15px] dark:text-slate-400">
                Pick a tool, upload your files and tune the settings. Every card below opens a real conversion backed by a real engine.
              </p>
            </div>
            {query.trim() && (
              <p className="shrink-0 text-sm font-semibold text-brand-700 dark:text-brand-300" role="status">
                {filtered.length} result{filtered.length === 1 ? '' : 's'} for “{query.trim()}”
              </p>
            )}
          </div>

          <div className="mt-7 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div className="no-scrollbar -mx-1 flex gap-2 overflow-x-auto px-1 pb-1" role="tablist" aria-label="Tool categories">
              {CATEGORIES.map((item) => {
                const count = item.id === 'all' ? TOOLS.length : TOOLS.filter((tool) => tool.category === item.id).length;
                const active = category === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    onClick={() => setCategory(item.id)}
                    className={classNames(
                      'inline-flex shrink-0 items-center gap-2 rounded-full px-4 py-2 text-[13px] font-bold transition-all focus-visible:ring-2 focus-visible:ring-brand-500',
                      active
                        ? 'bg-ink-900 text-white shadow-[0_10px_24px_-12px_rgba(11,27,63,0.7)] dark:bg-white dark:text-slate-900'
                        : 'border border-slate-200 bg-white text-slate-600 hover:border-brand-300 hover:text-brand-700 dark:border-white/10 dark:bg-white/[0.03] dark:text-slate-300 dark:hover:border-brand-400/40 dark:hover:text-white',
                    )}
                  >
                    {item.label}
                    <span className={classNames('rounded-full px-1.5 py-0.5 text-[10px] font-extrabold', active ? 'bg-white/15 text-white dark:bg-slate-900/10 dark:text-slate-700' : 'bg-slate-100 text-slate-500 dark:bg-white/[0.07] dark:text-slate-400')}>{count}</span>
                  </button>
                );
              })}
            </div>
            <div className="relative w-full lg:w-72">
              <label htmlFor="explorer-search" className="sr-only">Filter tools by name</label>
              <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
              <input
                id="explorer-search"
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Filter tools…"
                className="input !py-2.5 !pl-10"
                autoComplete="off"
              />
            </div>
          </div>

          {filtered.length > 0 ? (
            <>
              <div className="mt-7 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
                {visibleTools.map((tool) => (
                  <ToolCard
                    key={tool.id}
                    tool={tool}
                    available={status === 'ready' ? serverTools[tool.id]?.available !== false : true}
                    unavailableReason={serverTools[tool.id]?.unavailable_reason || ''}
                  />
                ))}
              </div>
              {isDefaultView && filtered.length > 12 && (
                <div className="mt-8 flex justify-center">
                  <button type="button" onClick={() => setShowAll((value) => !value)} className="btn-secondary !px-6 !py-3">
                    {showAll ? 'Show fewer tools' : `Show all ${filtered.length} tools`}
                    <ArrowRight className={classNames('h-4 w-4 transition-transform', showAll && 'rotate-90')} aria-hidden="true" />
                  </button>
                </div>
              )}
            </>
          ) : (
            <div className="mt-10 rounded-3xl border border-dashed border-slate-300 bg-white/60 px-6 py-14 text-center dark:border-white/15 dark:bg-white/[0.02]">
              <span className="mx-auto inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 text-slate-500 dark:bg-white/[0.06] dark:text-slate-300">
                <Search className="h-5 w-5" aria-hidden="true" />
              </span>
              <h3 className="mt-4 text-lg font-bold text-slate-900 dark:text-white">No tools match “{query.trim()}”</h3>
              <p className="mx-auto mt-1.5 max-w-md text-sm text-slate-500 dark:text-slate-400">Try a format pair like “PDF to Word”, a task like “sign” or “compress”, or clear the search to see every tool.</p>
              <button type="button" onClick={() => { setQuery(''); setCategory('all'); }} className="btn-secondary mt-5">
                Clear search
              </button>
            </div>
          )}
        </div>
      </section>

      {/* ── Recently used ────────────────────────────────────────────────── */}
      <section className="pb-4 sm:pb-8" aria-labelledby="recent-heading">
        <div className="section-pad">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <h2 id="recent-heading" className="text-xl font-extrabold tracking-[-0.025em] text-slate-900 dark:text-white">Recently used tools</h2>
              <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">Your shortcuts, stored only in this browser.</p>
            </div>
            {recentTools.length > 0 && (
              <Link to="/history" className="inline-flex items-center gap-1.5 text-sm font-semibold text-brand-700 hover:text-brand-800 dark:text-brand-300 dark:hover:text-brand-200">
                Session history <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            )}
          </div>
          {recentTools.length > 0 ? (
            <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {recentTools.map((tool) => {
                const accent = ACCENTS[tool.accent] ?? ACCENTS.blue;
                const Icon = tool.icon;
                return (
                  <Link
                    key={tool.id}
                    to={`/tool/${tool.id}`}
                    className="group flex items-center gap-3.5 rounded-2xl border border-slate-200/80 bg-white p-3.5 shadow-soft transition-all duration-200 hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-lift focus-visible:ring-2 focus-visible:ring-brand-500 dark:border-white/[0.08] dark:bg-[#0D1628] dark:hover:border-brand-400/40"
                  >
                    <span className={classNames('inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl', accent.tile)}>
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-bold text-slate-900 transition-colors group-hover:text-brand-700 dark:text-white dark:group-hover:text-brand-300">{tool.name}</span>
                      <span className="mt-0.5 block truncate text-xs text-slate-500 dark:text-slate-400">{tool.short}</span>
                    </span>
                    <ArrowRight className="h-4 w-4 shrink-0 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:text-brand-500" aria-hidden="true" />
                  </Link>
                );
              })}
            </div>
          ) : (
            <div className="mt-5 flex flex-col items-start justify-between gap-4 rounded-2xl border border-dashed border-slate-300 bg-white/50 px-5 py-4 sm:flex-row sm:items-center dark:border-white/15 dark:bg-white/[0.02]">
              <div className="flex items-center gap-3">
                <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-slate-100 text-slate-500 dark:bg-white/[0.06] dark:text-slate-300">
                  <Clock3 className="h-5 w-5" aria-hidden="true" />
                </span>
                <p className="text-sm text-slate-600 dark:text-slate-400">Tools you open will appear here for quick access. Start with one of the popular conversions below.</p>
              </div>
              <a href="#popular" className="btn-secondary shrink-0 !py-2">Browse popular</a>
            </div>
          )}
        </div>
      </section>

      {/* ── Popular conversions ──────────────────────────────────────────── */}
      <section id="popular" className="scroll-mt-24 py-12 sm:py-16">
        <div className="section-pad">
          <div className="relative overflow-hidden rounded-[2rem] bg-ink-950 px-5 py-9 text-white shadow-[0_40px_100px_-40px_rgba(11,27,63,0.8)] sm:px-9 sm:py-11">
            <div className="pointer-events-none absolute inset-0 dot-grid opacity-[0.35]" aria-hidden="true" />
            <div className="pointer-events-none absolute -right-20 -top-24 h-80 w-80 rounded-full bg-brand-500/40 blur-[100px]" aria-hidden="true" />
            <div className="pointer-events-none absolute -bottom-28 left-1/4 h-72 w-72 rounded-full bg-cyan-400/20 blur-[100px]" aria-hidden="true" />
            <div className="relative flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
              <div>
                <span className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.06] px-3 py-1.5 text-[11px] font-bold uppercase tracking-[0.16em] text-brand-200">
                  <Sparkles className="h-3.5 w-3.5" aria-hidden="true" /> Most used
                </span>
                <h2 className="mt-4 text-3xl font-extrabold tracking-[-0.035em] sm:text-4xl">Popular conversions</h2>
                <p className="mt-2 max-w-xl text-sm leading-relaxed text-slate-300">The jobs people run every day — fast, private, and finished with files that still look like your originals.</p>
              </div>
              <button type="button" onClick={() => jumpToTools('')} className="inline-flex shrink-0 items-center gap-2 self-start rounded-xl border border-white/15 bg-white/[0.06] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-white/[0.12] focus-visible:ring-2 focus-visible:ring-brand-300 sm:self-auto">
                Explore all {TOOLS.length} tools <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>

            <div className="relative mt-8 grid gap-2.5 md:grid-cols-2">
              {popularTools.map((tool, index) => {
                const accent = ACCENTS[tool.accent] ?? ACCENTS.blue;
                const Icon = tool.icon;
                return (
                  <Link
                    key={tool.id}
                    to={`/tool/${tool.id}`}
                    className="group flex items-center gap-4 rounded-2xl border border-white/[0.08] bg-white/[0.045] p-3.5 transition-all duration-300 hover:-translate-y-0.5 hover:border-white/20 hover:bg-white/[0.09] focus-visible:ring-2 focus-visible:ring-brand-300 sm:p-4"
                  >
                    <span className="w-6 shrink-0 text-center text-xs font-extrabold tabular-nums text-white/35">{String(index + 1).padStart(2, '0')}</span>
                    <span className={classNames('inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl', accent.tile)}>
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-sm font-bold text-white">{tool.name}</span>
                      <span className="mt-0.5 block truncate text-xs text-slate-300/85">{tool.short}</span>
                    </span>
                    <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-white/15 text-white/60 transition-all group-hover:border-transparent group-hover:bg-white group-hover:text-ink-900">
                      <ArrowRight className="h-4 w-4" aria-hidden="true" />
                    </span>
                  </Link>
                );
              })}
            </div>
          </div>
        </div>
      </section>

      {/* ── How it works ─────────────────────────────────────────────────── */}
      <section className="py-10 sm:py-14" aria-labelledby="how-heading">
        <div className="section-pad">
          <div className="grid gap-4 md:grid-cols-3">
            {[
              { step: '01', icon: Download, title: 'Drop in your files', body: 'Choose a tool, then drag and drop one file or fifty. Previews and file details appear before you convert.' },
              { step: '02', icon: Layers, title: 'Tune the conversion', body: 'Pick pages, quality, compression, OCR language, watermark text or signature placement. Only relevant settings are shown.' },
              { step: '03', icon: FileCheck2, title: 'Download and move on', body: 'Follow real progress, then download each file or one ZIP. Results stay in this session for quick re-downloads.' },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <div key={item.step} className="pfile-card p-6">
                  <div className="flex items-center justify-between">
                    <span className="inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-brand-50 text-brand-600 dark:bg-brand-500/10 dark:text-brand-300">
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </span>
                    <span className="text-3xl font-extrabold tracking-[-0.05em] text-slate-200 dark:text-white/10">{item.step}</span>
                  </div>
                  <h3 className="mt-5 text-base font-bold text-slate-900 dark:text-white">{item.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-400">{item.body}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* ── Features ─────────────────────────────────────────────────────── */}
      <section id="features" className="scroll-mt-24 py-12 sm:py-16">
        <div className="section-pad">
          <div className="mx-auto max-w-2xl text-center">
            <span className="eyebrow">Why Pfile</span>
            <h2 className="mt-4 text-3xl font-extrabold tracking-[-0.035em] text-slate-900 sm:text-4xl dark:text-white">Serious about your formatting</h2>
            <p className="mt-3 text-sm leading-relaxed text-slate-600 sm:text-[15px] dark:text-slate-400">
              A converter is only useful if the result is still your document. Pfile is built around that idea.
            </p>
          </div>
          <div className="mt-9 grid gap-4 sm:grid-cols-2">
            {FEATURES.map((feature, index) => {
              const accent = ACCENTS[feature.accent] ?? ACCENTS.blue;
              const Icon = feature.icon;
              return (
                <div key={feature.title} className={classNames('pfile-card p-6 sm:p-7', index === 0 && 'sm:col-span-2')}>
                  <div className={classNames('flex h-full flex-col gap-5', index === 0 && 'sm:flex-row sm:items-start sm:gap-6')}>
                    <span className={classNames('inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl', accent.tile)}>
                      <Icon className="h-[22px] w-[22px]" aria-hidden="true" />
                    </span>
                    <div>
                      <h3 className="text-lg font-bold tracking-[-0.015em] text-slate-900 dark:text-white">{feature.title}</h3>
                      <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-400">{feature.body}</p>
                      {index === 0 && (
                        <div className="mt-4 flex flex-wrap gap-2">
                          {['LibreOffice', 'MuPDF', 'Ghostscript', 'Tesseract', 'Chromium'].map((name) => (
                            <span key={name} className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-bold text-slate-600 dark:border-white/10 dark:bg-white/[0.03] dark:text-slate-300">{name}</span>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="mt-6 flex flex-col items-start justify-between gap-4 rounded-3xl border border-slate-200/80 bg-gradient-to-r from-brand-50 via-white to-cyan-50 px-6 py-6 sm:flex-row sm:items-center dark:border-white/[0.08] dark:from-brand-500/[0.08] dark:via-[#0D1628] dark:to-cyan-500/[0.06]">
            <div className="flex items-start gap-3">
              <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white text-brand-600 shadow-sm dark:bg-white/[0.06] dark:text-brand-300">
                <Lock className="h-5 w-5" aria-hidden="true" />
              </span>
              <div>
                <h3 className="text-sm font-bold text-slate-900 dark:text-white">Ready to convert something?</h3>
                <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-400">No sign-up, no watermark, no file hoarding. Pick a tool and finish the job in seconds.</p>
              </div>
            </div>
            <button type="button" onClick={() => jumpToTools('')} className="btn-primary shrink-0">
              Browse the toolkit <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      </section>
    </main>
  );
}
