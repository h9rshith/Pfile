import { Link } from 'react-router-dom';
import { ArrowLeft, FileQuestion } from 'lucide-react';

export function NotFoundPage() {
  return (
    <main className="section-pad flex min-h-[62vh] flex-col items-center justify-center py-20 text-center">
      <span className="inline-flex h-16 w-16 items-center justify-center rounded-2xl bg-brand-50 text-brand-600 dark:bg-brand-500/10 dark:text-brand-300">
        <FileQuestion className="h-8 w-8" aria-hidden="true" />
      </span>
      <p className="mt-6 text-xs font-bold uppercase tracking-[0.2em] text-brand-600 dark:text-brand-300">404</p>
      <h1 className="mt-2 text-3xl font-extrabold tracking-[-0.035em] text-slate-900 dark:text-white">This page could not be found</h1>
      <p className="mt-3 max-w-md text-sm leading-relaxed text-slate-500 dark:text-slate-400">
        The address may be mistyped, or the page has moved. Your files and session history are safe.
      </p>
      <Link to="/" className="btn-primary mt-7">
        <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Back to Pfile home
      </Link>
    </main>
  );
}
