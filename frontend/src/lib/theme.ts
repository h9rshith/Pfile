export type Accent = 'blue' | 'violet' | 'emerald' | 'amber' | 'rose' | 'cyan' | 'indigo' | 'slate';

/** Static Tailwind classes per accent so the JIT compiler can see every class. */
export const ACCENTS: Record<Accent, { tile: string; ring: string; blob: string; text: string }> = {
  blue: {
    tile: 'bg-blue-50 text-blue-600 dark:bg-blue-500/10 dark:text-blue-300',
    ring: 'group-hover:border-blue-300/80 dark:group-hover:border-blue-400/30',
    blob: 'from-blue-500 to-indigo-500',
    text: 'text-blue-600 dark:text-blue-300',
  },
  violet: {
    tile: 'bg-violet-50 text-violet-600 dark:bg-violet-500/10 dark:text-violet-300',
    ring: 'group-hover:border-violet-300/80 dark:group-hover:border-violet-400/30',
    blob: 'from-violet-500 to-fuchsia-500',
    text: 'text-violet-600 dark:text-violet-300',
  },
  emerald: {
    tile: 'bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10 dark:text-emerald-300',
    ring: 'group-hover:border-emerald-300/80 dark:group-hover:border-emerald-400/30',
    blob: 'from-emerald-500 to-teal-500',
    text: 'text-emerald-600 dark:text-emerald-300',
  },
  amber: {
    tile: 'bg-amber-50 text-amber-600 dark:bg-amber-500/10 dark:text-amber-300',
    ring: 'group-hover:border-amber-300/80 dark:group-hover:border-amber-400/30',
    blob: 'from-amber-500 to-orange-500',
    text: 'text-amber-600 dark:text-amber-300',
  },
  rose: {
    tile: 'bg-rose-50 text-rose-600 dark:bg-rose-500/10 dark:text-rose-300',
    ring: 'group-hover:border-rose-300/80 dark:group-hover:border-rose-400/30',
    blob: 'from-rose-500 to-pink-500',
    text: 'text-rose-600 dark:text-rose-300',
  },
  cyan: {
    tile: 'bg-cyan-50 text-cyan-600 dark:bg-cyan-500/10 dark:text-cyan-300',
    ring: 'group-hover:border-cyan-300/80 dark:group-hover:border-cyan-400/30',
    blob: 'from-cyan-500 to-sky-500',
    text: 'text-cyan-600 dark:text-cyan-300',
  },
  indigo: {
    tile: 'bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-300',
    ring: 'group-hover:border-indigo-300/80 dark:group-hover:border-indigo-400/30',
    blob: 'from-indigo-500 to-blue-500',
    text: 'text-indigo-600 dark:text-indigo-300',
  },
  slate: {
    tile: 'bg-slate-100 text-slate-600 dark:bg-white/[0.06] dark:text-slate-300',
    ring: 'group-hover:border-slate-300 dark:group-hover:border-white/20',
    blob: 'from-slate-600 to-slate-800',
    text: 'text-slate-600 dark:text-slate-300',
  },
};
