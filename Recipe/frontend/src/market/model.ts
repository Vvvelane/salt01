import type { Bar, BarsResponse } from '../types';

export type Frequency = BarsResponse['freq'];
export type Tool = 'pointer' | 'pen' | 'line' | 'area' | 'profile' | 'erase';
export type PricePoint = { ts: string; price: number };
export type Mark = { id: string; kind: 'line' | 'area' | 'profile' | 'pen'; a: PricePoint; b: PricePoint; points?: PricePoint[] };
export type BarWindow = BarsResponse & { base: number };
export type Terms = { tick: number | null; multiplier: number | null };
type History = [number | null, string][];
export type Rules = {
  contracts: Record<string, Terms>;
  tick: History; multiplier: History; fee_rate: History; slippage_ticks: History;
};
export type Profile = {
  bins: { low: number; high: number; volume: number }[];
  minutes: number; volume: number; poc: number | null; tick?: number;
};

export const EMPTY_RULES: Rules = { contracts: {}, tick: [], multiplier: [], fee_rate: [], slippage_ticks: [] };
export const priceText = (value?: number | null) => value == null || !Number.isFinite(value) ? '—' : Number(value.toFixed(6)).toString();
export const minuteText = (ts: string) => ts.slice(0, 16).replace('T', ' ');
export const clamp = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high);
export const isPriceBar = (bar: Bar): bar is Bar & { open: number; high: number; low: number; close: number } =>
  bar.open != null && bar.high != null && bar.low != null && bar.close != null &&
  bar.low > 0 && bar.high >= bar.low && bar.open >= bar.low && bar.open <= bar.high && bar.close >= bar.low && bar.close <= bar.high;

// Return the insertion index. Anchors are exchange-local ISO timestamps in chronological order.
export function indexAt(rows: Bar[], ts: string) {
  let lo = 0, hi = rows.length;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (rows[mid].ts < ts) lo = mid + 1; else hi = mid;
  }
  return lo;
}
export function asOf(history: History, date: string) {
  for (let i = history.length - 1; i >= 0; i--) if (history[i][1] <= date) return history[i][0];
  return null;
}
export function tickAt(rules: Rules, bar: Bar) {
  const date = bar.trading_day ?? bar.ts.slice(0, 10);
  return asOf(rules.tick, date) ?? rules.contracts[bar.contract ?? '']?.tick ?? null;
}

export function minuteProfile(rows: Bar[], tick: number): Profile {
  let floor = Infinity, ceil = -Infinity, minutes = 0, total = 0;
  for (const b of rows) {
    if (!isPriceBar(b) || !(b.volume && b.volume > 0)) continue;
    floor = Math.min(floor, Math.round(b.low / tick));
    ceil = Math.max(ceil, Math.round(b.high / tick));
    total += b.volume; minutes++;
  }
  if (!minutes) return { bins: [], minutes: 0, poc: null, volume: 0 };
  const width = Math.max(1, Math.ceil((ceil - floor + 1) / 64));
  const bins = Array.from({ length: Math.ceil((ceil - floor + 1) / width) }, (_, j) => ({
    low: (floor + j * width) * tick, high: Math.min(ceil, floor + (j + 1) * width - 1) * tick, volume: 0,
  }));
  for (const b of rows) {
    if (!isPriceBar(b) || !(b.volume && b.volume > 0)) continue;
    const lo = Math.round(b.low / tick), hi = Math.round(b.high / tick), unit = b.volume / (hi - lo + 1);
    for (let j = Math.floor((lo - floor) / width); j <= Math.floor((hi - floor) / width); j++) {
      const first = floor + j * width;
      bins[j].volume += (Math.min(hi, first + width - 1) - Math.max(lo, first) + 1) * unit;
    }
  }
  const poc = bins.reduce((best, bin, i) => bin.volume > bins[best].volume ? i : best, 0);
  return { bins, poc, tick, minutes, volume: total };
}
