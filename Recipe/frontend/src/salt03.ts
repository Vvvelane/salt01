export type Salt03Configuration = {
  id: string;
  es: string;
  label: string;
  k_l: number;
  horizon: number;
  k_e: number | null;
  k_g: number;
  b_e: number | null;
  b_e_rule: string | null;
  version: string;
  holdout_start: string;
  data_end: string;
};

export type Salt03Catalog = {
  products: { id: string; name: string }[];
  configurations: (Salt03Configuration & { products: string[] })[];
};

export type Salt03Stage = 'market' | 'es' | 'gap' | 'label';
export type Salt03Counts = Record<Salt03Stage | 'daily', number>;
export type Salt03Source = { product: string; start: string; created_at: string; output: string; resolved_b_e: number | null };
export type Salt03Summary = {
  configuration: Salt03Configuration;
  scope: string | null;
  start: string;
  latest_output: string;
  products: (Salt03Source & { counts: Salt03Counts })[];
  missing: string[];
  counts: Salt03Counts;
  reasons: Record<'gap' | 'label', Record<string, number>>;
  touches: Record<string, number>;
  dependence: { count: number; mean: number | null; sum: number; holding: number | null };
};

export type ProjectionPoint = [number | null, number | null, number | null, number];
export type Salt03Projection = {
  axes: [string, string, string];
  configuration: Salt03Configuration;
  points: ProjectionPoint[];
  products: number;
  missing: string[];
};

export const ES_METHODS = [
  { value: 'ES0_DailyAll', label: 'ES0' },
  { value: 'ES1_DailyClose_Fixed_Dense', label: 'Fixed Dense' },
  { value: 'ES1_DailyClose_Fixed_Balanced', label: 'Fixed Balanced' },
  { value: 'ES1_DailyClose_Dynamic_ATR_Dense', label: 'ATR Dense' },
  { value: 'ES1_DailyClose_Dynamic_ATR_Balanced', label: 'ATR Balanced' },
];
export const LABEL_METHODS = [{ value: 'L1_Dynamic_ATR', label: 'ATR' }];

export const SALT03_ES_NAMES: Record<string, string> = {
  ES0_DailyAll: 'ES0 Daily All',
  ES1_DailyClose_Fixed: 'ES1 Fixed CUSUM',
  ES1_DailyClose_Dynamic: 'ES1 Qret CUSUM',
  ES1_DailyClose_Dynamic_ATR: 'ES1 Qatr CUSUM',
};
export const SALT03_LABEL_NAMES: Record<string, string> = { L0_Fixed: 'L0 Fixed', L1_Dynamic: 'L1 Qret', L1_Dynamic_ATR: 'ATR Label' };
export const esName = (name: string) => ES_METHODS.find(item => item.value === name)?.label ?? SALT03_ES_NAMES[name] ?? name;
export const labelName = (name: string) => SALT03_LABEL_NAMES[name] ?? name;
export const displayScale = (value: number) => Math.abs(value - Math.SQRT2) < 1e-10 ? '√2' : String(value);

export type AvailableRuns = Salt03Catalog['configurations'];
export type AvailableRun = AvailableRuns[number];
export const pairKey = (item: Salt03Configuration) => `${item.k_l}/${item.horizon}`;

export function preferredRun(options: AvailableRuns, current?: Salt03Configuration) {
  const score = (item: AvailableRun) =>
    32 * Number(item.es === (current?.es ?? 'ES1_DailyClose_Fixed_Balanced')) +
    16 * Number(item.label === (current?.label ?? 'L1_Dynamic_ATR')) +
    8 * Number(item.horizon === (current?.horizon ?? 7) && item.k_l === (current?.k_l ?? 1)) +
    4 * Number(item.k_e === (current?.k_e ?? 1)) +
    2 * Number(item.k_g === (current?.k_g ?? 10)) +
    Number(item.version === current?.version && item.holdout_start === current.holdout_start && item.data_end === current.data_end);
  return [...options].sort((a, b) => score(b) - score(a) || b.products.length - a.products.length ||
    b.version.localeCompare(a.version, undefined, { numeric: true }))[0] as AvailableRun | undefined;
}

export function numericChoices<T extends number | string>(runs: AvailableRuns, key: (run: AvailableRun) => T,
  label: (run: AvailableRun) => string, order: (a: AvailableRun, b: AvailableRun) => number) {
  return [...new Map([...runs].sort(order).map(run => [key(run), { value: key(run), label: label(run) }])).values()];
}

export function labelPairs(runs: AvailableRuns) {
  return numericChoices(runs, pairKey, run => `${displayScale(run.k_l)} / ${run.horizon}`,
    (a, b) => a.k_l - b.k_l || a.horizon - b.horizon);
}
