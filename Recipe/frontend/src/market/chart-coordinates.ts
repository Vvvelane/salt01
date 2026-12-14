import type { Bar } from '../types';
import { clamp, indexAt, type Mark, type PricePoint } from './model';

/** SALT03 times are exchange-local minutes with a space, while market bars use ISO timestamps. */
export function eventBarIndex(rows: Bar[], freq: 'daily' | '1min', day: string, time: string) {
  const key = freq === 'daily' ? day : time.slice(0, 16).replace(' ', 'T');
  const index = indexAt(rows, key);
  return rows[index]?.ts.startsWith(key) ? index : -1;
}

/** Move in trading-bar steps. Off-window anchors retain their wall-clock offset until loaded. */
export function shiftMark(rows: Bar[], mark: Mark, requested: number, priceShift: number, origin: number): Mark {
  const points = [mark.a, mark.b, ...(mark.points ?? [])];
  const inside = points.filter(p => p.ts >= rows[0].ts && p.ts <= rows.at(-1)!.ts).map(p => indexAt(rows, p.ts));
  const barsShift = inside.length
    ? clamp(requested, -Math.min(...inside), rows.length - 1 - Math.max(...inside))
    : requested;
  const dy = mark.kind === 'profile' ? 0 : priceShift;
  if (!barsShift && !dy) return mark;
  const here = clamp(origin, 0, rows.length - 1);
  const there = clamp(here + barsShift, 0, rows.length - 1);
  const wallShift = Date.parse(rows[there].ts + 'Z') - Date.parse(rows[here].ts + 'Z');
  const shift = (p: PricePoint) => {
    const i = indexAt(rows, p.ts);
    let ts = p.ts;
    if (barsShift && rows[i]?.ts === p.ts) ts = rows[clamp(i + barsShift, 0, rows.length - 1)].ts;
    else if (barsShift && wallShift) {
      const moved = Date.parse(p.ts + 'Z') + wallShift;
      if (Number.isFinite(moved)) ts = new Date(moved).toISOString().slice(0,-1);
    }
    return { ts, price: p.price + dy };
  };
  return { ...mark, a: shift(mark.a), b: shift(mark.b), points: mark.points?.map(shift) };
}
