import { useId } from 'react';

interface LogoProps {
  className?: string;
  markOnly?: boolean;
  inverted?: boolean;
}

/** Pfile's mark: a folded document with precision lines inside a deep-blue tile. */
export function Logo({ className = '', markOnly = false, inverted = false }: LogoProps) {
  const id = useId().replace(/:/g, '');
  return (
    <span className={`inline-flex items-center gap-2.5 ${className}`}>
      <svg viewBox="0 0 48 48" className="h-9 w-9 shrink-0" aria-hidden="true">
        <defs>
          <linearGradient id={`${id}-bg`} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#3B7BFF" />
            <stop offset="1" stopColor="#0B1B3F" />
          </linearGradient>
        </defs>
        <rect width="48" height="48" rx="13" fill={`url(#${id}-bg)`} />
        <path d="M15 10.5h12.5l7 7V35a2.5 2.5 0 0 1-2.5 2.5H15A2.5 2.5 0 0 1 12.5 35V13A2.5 2.5 0 0 1 15 10.5Z" fill="#fff" />
        <path d="M27.5 10.5v7h7" fill="none" stroke="#9DBBFF" strokeWidth="2.4" strokeLinejoin="round" />
        <path d="M18.5 26h11M18.5 31.5h7" stroke="#2458E6" strokeWidth="2.6" strokeLinecap="round" />
        <circle cx="36.5" cy="11.5" r="3.2" fill="#22D3EE" stroke="#0B1B3F" strokeWidth="1.5" />
      </svg>
      {!markOnly && (
        <span className={`text-[22px] font-extrabold leading-none tracking-[-0.045em] ${inverted ? 'text-white' : 'text-slate-900 dark:text-white'}`}>
          pfile<span className="text-brand-500">.</span>
        </span>
      )}
    </span>
  );
}
