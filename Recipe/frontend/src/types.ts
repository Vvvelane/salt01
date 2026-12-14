export type Product = { id: string; code: string; name: string; salt03?: boolean; salt04?: boolean; main_freqs?: ('daily' | '1min')[]; contract_freqs?: ('daily' | '1min')[] };
export type ParameterMetric = 'sharpe' | 'annual_return' | 'max_drawdown';
export type ParameterRow = { product: string; n: number } & Record<ParameterMetric, number | null>;
export type ParameterResults = { source: string; products: Product[]; ns: number[]; rows: ParameterRow[] };
export type Exchange = { id: string; name: string; products: Product[] };
export type Universe = { phase: string; source: string; exchanges: Exchange[] };

export type DatabaseDomain = {
  id: string;
  name: string;
  name_en: string;
  file_count: number;
  size_bytes: number;
  hash_registered: number;
  hash_total: number;
  verified_files: number;
  review_files: number;
  coverage_products: number | null;
  coverage_total: number | null;
  available_pairs: number;
  total_pairs: number;
  series_count: number | null;
  integrity: 'unverified' | 'verified' | 'review';
};
export type DatabaseProduct = {
  exchange_id: string;
  exchange_code: string;
  exchange_name: string;
  product_id: string;
  product_code: string;
  product_name: string;
  status: string;
  has_market: boolean;
};
export type DatabaseAvailability = {
  dataset_key: string;
  product_id: string;
  status: string;
  row_count: number;
  series_count: number;
  min_time: string | null;
  max_time: string | null;
  content_revision: string | null;
  schema_version: string | null;
};
export type DatabaseBatch = {
  run_id: string;
  created_at: string | null;
  completed_at: string | null;
  status: string;
  item_count: number;
  actions: Record<string, number>;
  provider: string | null;
  path: string;
};
export type DatabaseOverview = {
  source: string;
  catalog: { revision: string | null; built_at: string | null; schema_version: string | null };
  manifests: { raw: Record<string, string | number | null>; derived: Record<string, string | number | null> };
  metrics: {
    registered_files: number; registered_bytes: number; hash_registered: number; hash_total: number;
    verified_files: number; unverified_files: number; review_files: number; product_count: number; market_series: number;
  };
  domains: DatabaseDomain[];
  products: DatabaseProduct[];
  availability: DatabaseAvailability[];
  quality: { assessed: boolean; events: number; product_summaries: number; status: string };
  recent_batches: DatabaseBatch[];
  read_only: boolean;
};
export type DatabaseFile = {
  kind: string;
  relative_path: string;
  dataset: string;
  manifest_kind: string;
  format: string;
  size_bytes: number;
  mtime_ns: number;
  sha256: string | null;
  row_count: number | null;
  schema_hash: string | null;
  schema_columns: string | null;
  scanned_at: string | null;
  observation: DatabaseObservationResult | null;
};
export type DatabaseFiles = {
  domain: string;
  product_id?: string;
  offset: number;
  limit: number;
  total: number;
  files: DatabaseFile[];
  scope_note: string;
};
export type DatabaseObservationResult = {
  status: string;
  stable?: boolean;
  matches?: boolean;
  expected_sha256?: string;
  observed_sha256?: string;
  expected_size_bytes?: number;
  observed_size_bytes?: number;
  size_matches?: boolean;
  mtime_matches?: boolean;
  checked_at?: string;
  message?: string;
  manifest_kind?: string;
};
export type DatabaseObservation = {
  task_id: string;
  relative_path: string;
  total_bytes: number;
  bytes_read: number;
  status: 'running' | 'complete' | 'cancelled';
  result: DatabaseObservationResult | null;
};

export type Bar = {
  ts: string;
  trading_day?: string | null;
  open: number | null;
  high: number | null;
  low: number | null;
  close: number | null;
  volume: number | null;
  amount: number | null;
  open_interest: number | null;
  contract: string | null;
  product_id: string;
};

export type BarsResponse = {
  product: Product;
  contract: string | null;
  freq: '1min' | 'daily';
  rows: Bar[];
  row_count: number;
  returned: number;
  first?: string | null;
  last?: string | null;
  truncated: boolean;
  has_before: boolean;
  has_after: boolean;
};

export type StructureType = 'directional' | 'conditional' | 'shape' | 'directional_conditional';
export type StructureScope = 'single' | 'cross_section' | 'multi_leg';

export type Expression = {
  expression_id: string;
  name: string;
  description: string;
  architecture_ref: string | null;
};

export type Family = {
  family_id: string;
  name: string;
  name_en: string;
  order: number;
  core_mechanism: string | null;
  core_hypothesis: string | null;
  legacy_families: string[];
  relations: Array<{ type: string; target: string; note: string }>;
  expressions: Expression[];
};

export type CardStructure = {
  type: StructureType;
  scope: StructureScope;
  data: string[];
  layer_separable: boolean;
};

export type FactorCard = {
  factor_id: string;
  family: string;
  expression: string;
  legacy_family: string;
  name: string;
  structure: CardStructure;
  tags: string[];
  construction_kind: string | null;
  idea_summary: string | null;
  mathematical_construction: string | null;
  observable_data: string | null;
  temporal_structure: string | null;
  competes_with: string[];
  composed_with: string[];
  economic_failure_modes: string | null;
  source: { document: string; line: number };
};

export type PracticedStrategy = { strategy_id: string; name: string; frequency: string };

export type Registry = {
  schema_version: string;
  generated_by: string;
  framework: {
    structure_types: Record<StructureType, { label: string; definition: string; standalone: boolean }>;
    scopes: Record<StructureScope, string>;
  };
  families: Family[];
  cards: FactorCard[];
  factorlab: Record<string, PracticedStrategy[]>;
};

export type Strategy = {
  strategy_id: string; factor_id: string; name: string; implementation: string; frequency: '1min' | 'daily';
  unit: 'currency' | 'return'; ready: boolean; available_products: string[]; generated_at: string | null;
  config_changed: boolean; execution: Record<string, unknown>; [key: string]: unknown;
};
export type ResearchCatalog = { version: string; strategies: Strategy[]; products: { product_id: string; name: string }[] };
export type Curve = { id: string; points: { date: string; value: number | null }[] };
export type Trade = Record<string, string | number | null>;
export type ResearchResults = {
  strategy: Strategy; curves: Curve[]; total: Curve;
  annual: { year: string; net: number; gross: number; fees: number }[];
  metrics: { net: number; drawdown: number; trades: number; win_rate: number | null; fees: number; average_fee: number | null };
  slippage: Record<string, number>; trades: Trade[];
  diagnostics: { attribution_reconciled?: boolean; attribution_error?: string; rankings?: Trade[]; positions?: Trade[];
    failed_rebalances?: number; pre_main_roll_closes?: number; insufficient_universe_days?: number;
    exit_reasons?: Record<string, number>; incomplete_products?: string[] };
};

export type Replay = { trade: Trade | null; bars: Bar[]; ranking: Trade | null; ranking_history?: Trade[]; sampled: boolean };

export type EventProduct = { product_id: string; name_cn: string; created_at: string; events: number; folder: string };
export type EventRow = {
  event_id: string; product_id: string; trading_day: string; bar_start: string; price_point: string; contract: string;
  direction: number; trigger_level: number; observed_price: number; event_h: number; gap_cross: boolean;
  y: number | null; label_status: string | null; touch: string | null; ret: number | null;
  label_start_bar: string | null; reference_price: number | null; t1_actual_bar: string | null;
  sum_rolls: number; feature_rolls: number | null; label_rolls: number | null; roll_status: string;
  nearest_roll_day: string | null; days_to_roll: number | null;
};
export type EventMarker = Pick<EventRow, 'event_id' | 'trading_day' | 'bar_start' | 'contract' | 'direction' |
  'observed_price' | 'label_start_bar'>;
export type EventSummary = {
  events: number; label?: Record<string, number>; touch?: Record<string, number>;
  direction?: Record<string, number>; by_year?: Record<string, number>;
};
export type EventsResponse = { rows: EventRow[]; total: number; summary: EventSummary };
/** 详情图的一根 K 线：1min 或按观察周期合并（t / te 为首末分钟，n 为分钟数）。 */
export type EventBar = {
  i: number; t: string; te: string; n: number; d: string; k: string; seg: number; off: number | null;
  o: number | null; h: number | null; l: number | null; c: number | null; ro: number; rh: number; rl: number; rc: number;
  v: number; ss: boolean; dn: boolean; sp: number | null; sn: number | null; H: number | null; cy: number;
};
export type EventCycle = {
  id: number; start_i: number | null; end_i: number | null; h: number; q_e: number; q_asof_day: string;
  start_time: string; end_time: string | null; start_reason: string; end_reason: string; end_direction: number;
  start_contract: string; p_base_raw: number; p_base: number | null; is_event_cycle: boolean;
};
export type EventRoll = {
  i: number; effective_day: string; old: string; new: string; gap: number | null; ref_old: number | null;
  ref_new: number | null; ref_bar: string | null; status: string; deferred_days: number;
};
export type EventRollOption = { effective_trading_day: string; old_contract: string; new_contract: string; roll_gap: number | null; status: string };
export type EventDetail = {
  event_id: string; product_id: string; name_cn: string; tf: string;
  coordinate: { anchor_segment: number; anchor_contract: string };
  window: { start_i: number; end_i: number; cycle_truncated: boolean };
  checks: { sum_replay_consistent: boolean; replayed_from: string };
  bars: EventBar[]; cycles: EventCycle[];
  /** 日线视图的 15 分钟收盘点：所在日 K 线序号 i、在当日 1min 中的位置 f（0–1）、拼接 / 原始收盘价、所属合约；其他周期为空 */
  close15: { i: number; f: number; c: number | null; rc: number; k: string }[];
  internal: { i: number | null; direction: number; s_pos: number; s_neg: number; h: number }[];
  plan: {
    plan_id: string; trading_day: string; contract: string; asof_day: string; asof_i: number | null;
    plan_asof: string; published_at: string; day_start_i: number; day_end_i: number;
    upper: number; lower: number; h: number; anchor_up: number; anchor_down: number;
    anchor_up_bar: string | null; anchor_down_bar: string | null;
    s_pos: number; s_neg: number; close_asof: number; cycle_id: number;
  };
  trigger: {
    i: number | null; rank: number; field: string; direction: number; level: number; observed: number;
    price: number | null; anchor: number; anchor_i: number | null; anchor_time: string; h: number; gap_cross: boolean; time: string; contract: string;
  };
  label: {
    status: string; rule: string; y: number | null; touch: string | null;
    ret: number | null; start_i: number | null; start_rank: number | null;
    start_time?: string | null; start_point: string | null; reference_price: number | null; trgt: number | null; trgt_asof_day: string | null;
    upper: number | null; lower: number | null; vertical_i: number | null; vertical_day: string | null; vertical_rank: number | null;
    t1_i: number | null; t1_rank: number | null; t1_point: string | null; t1_time: string | null;
    t1_price: number | null; rolls: number | null;
  };
  rolls: EventRoll[];
};
