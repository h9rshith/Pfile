import { useEffect, useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { ArrowUpRight, History, Home, LayoutGrid, Menu, Moon, Sun, X } from 'lucide-react';
import { Logo } from './Logo';
import { useTheme } from '../context/ThemeContext';
import { apiUrl } from '../lib/api';
import { classNames } from '../lib/utils';

const navLinkBase = 'inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-sm font-semibold transition-colors';

export function Navbar() {
  const { theme, toggleTheme } = useTheme();
  const [open, setOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    setOpen(false);
  }, [location.pathname, location.hash]);

  const links = (
    <>
      <NavLink
        to="/"
        end
        className={({ isActive }) => classNames(navLinkBase, isActive && !location.hash ? 'bg-slate-900/[0.05] text-slate-900 dark:bg-white/[0.08] dark:text-white' : 'text-slate-600 hover:bg-slate-900/[0.04] hover:text-slate-900 dark:text-slate-300 dark:hover:bg-white/[0.06] dark:hover:text-white')}
      >
        <Home className="h-4 w-4" aria-hidden="true" /> Home
      </NavLink>
      <Link
        to="/#tools"
        className={classNames(navLinkBase, 'text-slate-600 hover:bg-slate-900/[0.04] hover:text-slate-900 dark:text-slate-300 dark:hover:bg-white/[0.06] dark:hover:text-white')}
      >
        <LayoutGrid className="h-4 w-4" aria-hidden="true" /> All tools
      </Link>
      <NavLink
        to="/history"
        className={({ isActive }) => classNames(navLinkBase, isActive ? 'bg-slate-900/[0.05] text-slate-900 dark:bg-white/[0.08] dark:text-white' : 'text-slate-600 hover:bg-slate-900/[0.04] hover:text-slate-900 dark:text-slate-300 dark:hover:bg-white/[0.06] dark:hover:text-white')}
      >
        <History className="h-4 w-4" aria-hidden="true" /> History
      </NavLink>
    </>
  );

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200/70 bg-[#F6F8FC]/85 backdrop-blur-xl dark:border-white/[0.07] dark:bg-[#070D1B]/85">
      <div className="section-pad flex h-[68px] items-center justify-between gap-4">
        <Link to="/" className="rounded-xl focus-visible:ring-2 focus-visible:ring-brand-500" aria-label="Pfile home">
          <Logo />
        </Link>

        <nav className="hidden items-center gap-1 md:flex" aria-label="Main navigation">
          {links}
        </nav>

        <div className="flex items-center gap-2">
          <a
            href={apiUrl('/api/docs')}
            target="_blank"
            rel="noreferrer"
            className="hidden items-center gap-1 rounded-xl px-3 py-2 text-sm font-semibold text-slate-500 transition-colors hover:text-brand-600 lg:inline-flex dark:text-slate-400 dark:hover:text-brand-300"
          >
            API docs <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
          </a>
          <button
            type="button"
            onClick={toggleTheme}
            className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-slate-200 bg-white text-slate-600 transition-all hover:border-brand-300 hover:text-brand-600 focus-visible:ring-2 focus-visible:ring-brand-500 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-300 dark:hover:text-white"
            aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
            title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
          >
            {theme === 'dark' ? <Sun className="h-[18px] w-[18px]" aria-hidden="true" /> : <Moon className="h-[18px] w-[18px]" aria-hidden="true" />}
          </button>
          <button
            type="button"
            onClick={() => setOpen((value) => !value)}
            className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-slate-200 bg-white text-slate-700 focus-visible:ring-2 focus-visible:ring-brand-500 md:hidden dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-200"
            aria-label={open ? 'Close menu' : 'Open menu'}
            aria-expanded={open}
            aria-controls="mobile-menu"
          >
            {open ? <X className="h-[18px] w-[18px]" aria-hidden="true" /> : <Menu className="h-[18px] w-[18px]" aria-hidden="true" />}
          </button>
        </div>
      </div>
      {open && (
        <div id="mobile-menu" className="border-t border-slate-200/70 bg-[#F6F8FC] px-5 pb-4 pt-2 md:hidden dark:border-white/[0.07] dark:bg-[#070D1B]">
          <nav className="flex flex-col gap-1" aria-label="Mobile navigation">
            {links}
            <a
              href={apiUrl('/api/docs')}
              target="_blank"
              rel="noreferrer"
              className={classNames(navLinkBase, 'text-slate-600 dark:text-slate-300')}
            >
              API docs <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
            </a>
          </nav>
        </div>
      )}
    </header>
  );
}
