import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { errorMessage, getHealth, getServerTools, type HealthInfo, type ServerTool } from '../lib/api';

type CatalogStatus = 'loading' | 'ready' | 'error';

interface CatalogContextValue {
  status: CatalogStatus;
  error: string | null;
  health: HealthInfo | null;
  tools: Record<string, ServerTool>;
  refresh: () => void;
}

const CatalogContext = createContext<CatalogContextValue | null>(null);

export function CatalogProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<CatalogStatus>('loading');
  const [error, setError] = useState<string | null>(null);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [tools, setTools] = useState<Record<string, ServerTool>>({});
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setStatus('loading');
    setError(null);
    Promise.all([getHealth(), getServerTools()])
      .then(([healthInfo, toolsInfo]) => {
        if (cancelled) return;
        setHealth(healthInfo);
        setTools(Object.fromEntries(toolsInfo.tools.map((tool) => [tool.id, tool])));
        setStatus('ready');
      })
      .catch((err) => {
        if (cancelled) return;
        setError(errorMessage(err));
        setStatus('error');
      });
    return () => {
      cancelled = true;
    };
  }, [tick]);

  const refresh = useCallback(() => setTick((value) => value + 1), []);
  const value = useMemo(() => ({ status, error, health, tools, refresh }), [status, error, health, tools, refresh]);
  return <CatalogContext.Provider value={value}>{children}</CatalogContext.Provider>;
}

export function useCatalog(): CatalogContextValue {
  const context = useContext(CatalogContext);
  if (!context) throw new Error('useCatalog must be used inside CatalogProvider');
  return context;
}
