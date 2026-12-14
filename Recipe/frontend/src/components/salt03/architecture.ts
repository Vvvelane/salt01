import type { Salt03Summary } from '../../salt03';

export type Point = readonly [number, number];
export type Projection = 'iso' | 'plan';
export type Project = (x: number, y: number, z?: number) => Point;
export type Orientation = { azimuth: number; elevation: number };
export const DEFAULT_ORIENTATION: Orientation = { azimuth: 45, elevation: 32 };
export type NodeId = 'market' | 'es' | 'gap' | 'label' | 'drain' | 'feature' | 'cv' | 'purge' | 'fit' | 'validation' | 'oos' | 'final' | 'holdout';
export type Tone = 'teal' | 'blue' | 'violet' | 'amber' | 'ice';
export type Hit = { kind: 'node'; id: NodeId } | { kind: 'edge'; id: string };

export const NODES: Record<NodeId, { at: Point; name: string; zh: string; tone: Tone; height: number; size: Point }> = {
  market: { at: [104, 576], name: 'Market Data', zh: '行情数据', tone: 'teal', height: 66, size: [88, 88] },
  es: { at: [287, 555], name: 'Event Sampling', zh: '事件采样', tone: 'blue', height: 63, size: [92, 75] },
  gap: { at: [438, 597], name: 'Gap Filter', zh: '开盘筛选', tone: 'teal', height: 58, size: [86, 76] },
  label: { at: [584, 618], name: 'Triple Barrier', zh: '三重障碍', tone: 'violet', height: 65, size: [100, 76] },
  drain: { at: [440, 787], name: 'Excluded', zh: '排除样本', tone: 'amber', height: 38, size: [106, 73] },
  feature: { at: [753, 634], name: 'Feature Join', zh: '特征拼接', tone: 'violet', height: 65, size: [88, 80] },
  cv: { at: [926, 622], name: 'CV Split', zh: 'CV 分折', tone: 'ice', height: 49, size: [78, 75] },
  purge: { at: [999, 518], name: 'Purge / Embargo', zh: 'Purge / Embargo', tone: 'ice', height: 61, size: [74, 65] },
  fit: { at: [1124, 504], name: 'Fit', zh: '训练', tone: 'ice', height: 72, size: [72, 67] },
  validation: { at: [1012, 748], name: 'Validation', zh: '验证集', tone: 'ice', height: 52, size: [75, 66] },
  oos: { at: [1154, 725], name: 'OOS Evaluation', zh: '样本外评价', tone: 'ice', height: 57, size: [75, 66] },
  final: { at: [1263, 669], name: 'Final Fit', zh: '最终拟合', tone: 'ice', height: 58, size: [63, 60] },
  holdout: { at: [1084, 935], name: 'Hold-out', zh: 'Hold-out', tone: 'amber', height: 64, size: [83, 76] },
};

export const ZONES = [
  { id: 'input', x: 12, y: 473, w: 179, d: 207, tone: 'teal', label: 'MARKET DATA' },
  { id: 'sample', x: 220, y: 481, w: 439, d: 223, tone: 'blue', label: 'SAMPLE CONSTRUCTION' },
  { id: 'excluded', x: 366, y: 725, w: 145, d: 118, tone: 'amber', label: 'EXCLUSIONS' },
  { id: 'join', x: 687, y: 548, w: 132, d: 177, tone: 'violet', label: 'FEATURE MATRIX' },
  { id: 'validation', x: 850, y: 429, w: 474, d: 424, tone: 'ice', label: 'CROSS-VALIDATION' },
  { id: 'holdout', x: 1002, y: 871, w: 164, d: 142, tone: 'amber', label: 'FINAL TEST' },
] as const;

export const PALETTE: Record<Tone, { top: string; side: string; front: string; line: string; light: string; dark: string; deck: string; deckEdge: string }> = {
  teal: { top: '#dbfcf4', side: '#4a9f91', front: '#277b71', line: '#107c66', light: '#8bffe1', dark: '#164b48', deck: '#e2f2ea', deckEdge: '#92bdac' },
  blue: { top: '#e4f4ff', side: '#538fb8', front: '#336c9d', line: '#2678b2', light: '#91dfff', dark: '#263e62', deck: '#e3edf7', deckEdge: '#a1b7d2' },
  violet: { top: '#f0eaff', side: '#8e79bf', front: '#725aab', line: '#7555b2', light: '#ddbeff', dark: '#4a3c72', deck: '#eee9f6', deckEdge: '#b9aace' },
  amber: { top: '#fff0ce', side: '#cc9658', front: '#a56b38', line: '#bd711f', light: '#ffda83', dark: '#75482a', deck: '#f7ecdb', deckEdge: '#d6b58f' },
  ice: { top: '#f3f6f7', side: '#a8b9c1', front: '#8d9ea9', line: '#748b98', light: '#e4f1f2', dark: '#4c626d', deck: '#ecf1f1', deckEdge: '#b5c4c7' },
};

type Edge = { id: string; from: NodeId; to: NodeId; way: Point[]; tone: Tone; count: number | null };

export function buildEdges(summary: Salt03Summary | undefined): Edge[] {
  const c = summary?.counts;
  const es0 = summary?.configuration.es === 'ES0_DailyAll';
  return [
    { id: 'candidates', from: 'market', to: 'es', way: [[154, 574], [185, 574], [185, 555], [237, 555]], tone: 'teal', count: c?.market ?? null },
    { id: 'sampled', from: 'es', to: 'gap', way: [[337, 555], [360, 555], [360, 597], [390, 597]], tone: 'teal', count: c?.es ?? null },
    { id: 'qualified', from: 'gap', to: 'label', way: [[486, 597], [504, 597], [504, 617], [530, 617]], tone: 'teal', count: c?.gap ?? null },
    { id: 'labels', from: 'label', to: 'feature', way: [[639, 619], [662, 619], [662, 634], [705, 634]], tone: 'violet', count: c?.label ?? null },
    { id: 'excluded-es', from: 'es', to: 'drain', way: [[287, 597], [287, 744], [399, 744], [399, 774]], tone: 'amber', count: c && !es0 ? c.market - c.es : null },
    { id: 'excluded-gap', from: 'gap', to: 'drain', way: [[438, 641], [438, 744], [438, 785]], tone: 'amber', count: c ? c.es - c.gap : null },
    { id: 'excluded-label', from: 'label', to: 'drain', way: [[584, 662], [584, 767], [479, 767], [479, 790]], tone: 'amber', count: c ? c.gap - c.label : null },
    { id: 'matrix', from: 'feature', to: 'cv', way: [[799, 634], [829, 634], [829, 622], [881, 622]], tone: 'ice', count: null },
    { id: 'train-candidates', from: 'cv', to: 'purge', way: [[926, 579], [926, 518], [956, 518]], tone: 'ice', count: null },
    { id: 'train-legal', from: 'purge', to: 'fit', way: [[1042, 518], [1067, 518], [1067, 504], [1083, 504]], tone: 'ice', count: null },
    { id: 'test-split', from: 'cv', to: 'validation', way: [[926, 665], [926, 748], [970, 748]], tone: 'ice', count: null },
    { id: 'fit-result', from: 'fit', to: 'oos', way: [[1124, 543], [1124, 618], [1154, 618], [1154, 688]], tone: 'ice', count: null },
    { id: 'validation-result', from: 'validation', to: 'oos', way: [[1055, 748], [1085, 748], [1085, 725], [1111, 725]], tone: 'ice', count: null },
    { id: 'selection', from: 'oos', to: 'final', way: [[1197, 725], [1210, 725], [1210, 669], [1227, 669]], tone: 'ice', count: null },
    { id: 'holdout-gate', from: 'final', to: 'holdout', way: [[1263, 705], [1263, 895], [1084, 895]], tone: 'amber', count: null },
  ];
}

export function projection(mode: Projection, view: Orientation = DEFAULT_ORIENTATION): Project {
  if (mode === 'plan') return (x, y) => [x, y];
  const azimuth = view.azimuth * Math.PI / 180, elevation = view.elevation * Math.PI / 180;
  const sin = Math.sin(azimuth), cos = Math.cos(azimuth);
  const pitch = Math.sin(elevation), vertical = Math.cos(elevation);
  const scale = Math.sqrt(1.5);
  return (x, y, z = 0) => [scale * (cos * x + sin * y), scale * (pitch * (cos * y - sin * x) - vertical * z)];
}

export function sceneBounds(project: Project) {
  const projected = ZONES.flatMap(({ x, y, w, d }) => [project(x, y), project(x + w, y), project(x, y + d), project(x + w, y + d)]);
  for (const { at: [x, y], size: [w, d], height } of Object.values(NODES)) {
    for (const dx of [-w / 2, w / 2]) for (const dy of [-d / 2, d / 2]) {
      projected.push(project(x + dx, y + dy), project(x + dx, y + dy, height + 10));
    }
  }
  const left = Math.min(...projected.map(p => p[0]));
  const top = Math.min(...projected.map(p => p[1]));
  return { x: left - 37, y: top - 28, w: Math.max(...projected.map(p => p[0])) - left + 74, h: Math.max(...projected.map(p => p[1])) - top + 86 };
}

export function smoothWire(points: Point[]) {
  const commands = [`M${points[0].join(' ')}`];
  for (let i = 1; i + 1 < points.length; i++) {
    const prev = points[i - 1], corner = points[i], next = points[i + 1];
    const trim = (p: Point) => {
      const length = Math.hypot(p[0] - corner[0], p[1] - corner[1]);
      const factor = length ? Math.min(12 / length, .42) : 0;
      return [corner[0] + (p[0] - corner[0]) * factor, corner[1] + (p[1] - corner[1]) * factor];
    };
    commands.push(`L${trim(prev).join(' ')} Q${corner.join(' ')} ${trim(next).join(' ')}`);
  }
  return `${commands.join(' ')} L${points[points.length - 1].join(' ')}`;
}
