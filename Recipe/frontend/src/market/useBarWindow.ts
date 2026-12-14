import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api';
import type { BarsResponse } from '../types';
import type { BarWindow, Frequency } from './model';

export const PAGE_SIZE = 1600;
export const MAX_MINUTES = PAGE_SIZE * 3;
type Edge = 'before' | 'after';

export function joinPage(current: BarWindow, page: BarsResponse, edge: Edge): BarWindow {
  const older = edge === 'before';
  const boundary = older ? current.rows[0].ts : current.rows.at(-1)!.ts;
  const extra = page.rows.filter(b => older ? b.ts < boundary : b.ts > boundary);
  const merged = older ? [...extra, ...current.rows] : [...current.rows, ...extra];
  const overflow = Math.max(0, merged.length - MAX_MINUTES);
  const front = older ? 0 : overflow;
  const rows = merged.slice(front, older && overflow ? merged.length - overflow : undefined);
  return { ...current, rows, base: current.base - (older ? extra.length : 0) + front, returned: rows.length,
    has_before: older ? extra.length > 0 && page.has_before : current.has_before || overflow > 0,
    has_after: older ? current.has_after || overflow > 0 : extra.length > 0 && page.has_after };
}

export function useBarWindow(product: string, contract: string | undefined, freq: Frequency, anchor?: string) {
  const [tape, setTape] = useState<BarWindow>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);
  const current = useRef<BarWindow | undefined>(undefined);
  const session = useRef<AbortController | null>(null);
  const pending = useRef<{edge: Edge; promise: Promise<BarWindow | undefined>} | null>(null);
  const failedEdge = useRef<Edge | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    session.current = controller; current.current = undefined; pending.current = null; failedEdge.current = null;
    setTape(undefined); setBusy(true); setError('');
    api.bars({ product, contract, freq, anchor, limit: PAGE_SIZE }, controller.signal)
      .then(page => {
        if (controller.signal.aborted) return;
        current.current = { ...page, base: 0 }; setTape(current.current);
      }).catch(e => { if (!controller.signal.aborted) setError(String(e.message)); })
      .finally(() => { if (!controller.signal.aborted) setBusy(false); });
    return () => controller.abort();
  }, [product, contract, freq, anchor, retry]);

  const load = useCallback(async (edge: Edge): Promise<BarWindow | undefined> => {
    const old = current.current, controller = session.current;
    if (!old?.rows.length || !controller || controller.signal.aborted || !old[edge === 'before' ? 'has_before' : 'has_after']) return old;
    if (pending.current) {
      const other = pending.current;
      const result = await other.promise;
      return other.edge === edge || !result ? result : load(edge);
    }
    setBusy(true); setError(''); failedEdge.current = null;
    const boundary = edge === 'before' ? old.rows[0].ts : old.rows.at(-1)!.ts;
    const promise = api.bars({ product, contract, freq, [edge]: boundary, limit: PAGE_SIZE }, controller.signal)
      .then(page => {
        if (controller.signal.aborted) return undefined;
        const merged = joinPage(old, page, edge);
        current.current = merged; setTape(merged); return merged;
      }).catch(e => {
        if (!controller.signal.aborted) { failedEdge.current = edge; setError(String(e.message)); }
        return undefined;
      }).finally(() => { if (!controller.signal.aborted) { pending.current = null; setBusy(false); } });
    pending.current = { edge, promise };
    return promise;
  }, [product, contract, freq]);
  return { tape, busy, error, load, retry: () => failedEdge.current ? void load(failedEdge.current) : setRetry(n => n + 1) };
}
