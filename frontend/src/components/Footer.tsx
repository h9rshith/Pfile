import { Link } from 'react-router-dom';
import { ArrowUpRight, ShieldCheck } from 'lucide-react';
import { Logo } from './Logo';
import { apiUrl } from '../lib/api';

const footerGroups: Array<{ title: string; links: Array<{ label: string; to: string; external?: boolean }> }> = [
  {
    title: 'Product',
    links: [
      { label: 'All tools', to: '/#tools' },
      { label: 'Popular conversions', to: '/#popular' },
      { label: 'Session history', to: '/history' },
      { label: 'API reference', to: '/api/docs', external: true },
    ],
  },
  {
    title: 'PDF essentials',
    links: [
      { label: 'Merge PDF', to: '/tool/merge-pdf' },
      { label: 'Compress PDF', to: '/tool/compress-pdf' },
      { label: 'PDF to Word', to: '/tool/pdf-to-word' },
      { label: 'OCR PDF', to: '/tool/ocr-pdf' },
    ],
  },
  {
    title: 'Office essentials',
    links: [
      { label: 'Word to PDF', to: '/tool/word-to-pdf' },
      { label: 'PowerPoint to PDF', to: '/tool/powerpoint-to-pdf' },
      { label: 'Excel to PDF', to: '/tool/excel-to-pdf' },
      { label: 'PDF to Excel', to: '/tool/pdf-to-excel' },
    ],
  },
];

export function Footer() {
  return (
    <footer className="mt-24 border-t border-slate-200/80 bg-white/70 dark:border-white/[0.07] dark:bg-[#050A15]">
      <div className="section-pad grid gap-12 py-14 lg:grid-cols-[1.2fr_2fr]">
        <div className="max-w-sm">
          <Logo />
          <p className="mt-4 text-sm leading-relaxed text-slate-600 dark:text-slate-400">
            Every file. Every format. One powerful workspace. Pfile turns real conversion engines into a fast, private and remarkably simple document toolkit.
          </p>
          <div className="mt-5 inline-flex items-start gap-2.5 rounded-2xl border border-emerald-200/70 bg-emerald-50 px-3.5 py-2.5 text-xs leading-relaxed text-emerald-800 dark:border-emerald-400/20 dark:bg-emerald-400/10 dark:text-emerald-200">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            Uploads are validated by file signature and deleted automatically. Nothing is kept for training or sharing.
          </div>
        </div>
        <div className="grid grid-cols-2 gap-8 sm:grid-cols-3">
          {footerGroups.map((group) => (
            <div key={group.title}>
              <h2 className="text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">{group.title}</h2>
              <ul className="mt-4 space-y-2.5">
                {group.links.map((link) => (
                  <li key={link.label}>
                    {link.external ? (
                      <a
                        href={apiUrl(link.to)}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-sm text-slate-600 transition-colors hover:text-brand-600 dark:text-slate-300 dark:hover:text-brand-300"
                      >
                        {link.label} <ArrowUpRight className="h-3 w-3" aria-hidden="true" />
                      </a>
                    ) : (
                      <Link to={link.to} className="text-sm text-slate-600 transition-colors hover:text-brand-600 dark:text-slate-300 dark:hover:text-brand-300">
                        {link.label}
                      </Link>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </div>
      <div className="border-t border-slate-200/70 dark:border-white/[0.06]">
        <div className="section-pad flex flex-col items-start justify-between gap-3 py-5 text-xs text-slate-500 sm:flex-row sm:items-center dark:text-slate-400">
          <p>© {new Date().getFullYear()} Pfile. Built for document fidelity.</p>
          <p>LibreOffice · MuPDF · Ghostscript · Tesseract · Chromium</p>
        </div>
      </div>
    </footer>
  );
}
