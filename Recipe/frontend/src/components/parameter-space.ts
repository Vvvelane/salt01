import type { ParameterMetric, ParameterResults, ParameterRow } from '../types';

export const METRICS = [
  { key: 'sharpe', title: 'Sharpe', cn: '夏普比率', en: 'Sharpe ratio', color: '#91c5db', direction: 'higher' },
  { key: 'annual_return', title: 'Annualized return', cn: '年化收益率', en: 'Annualized return', color: '#e9ad7f', direction: 'higher' },
  { key: 'max_drawdown', title: 'Max drawdown', cn: '最大回撤', en: 'Maximum drawdown', color: '#df9db6', direction: 'lower' },
] as const;

export type Vec3 = [number, number, number];
export type Camera = { yaw: number; pitch: number; zoom: number; panX: number; panY: number };
export type Focus = { n: number | null; product: string | null };
export type SpacePoint = { row: ParameterRow; world: Vec3 };
export const INITIAL_CAMERA: Camera = { yaw: .56, pitch: .6, zoom: 1, panX: 0, panY: 0 };
export const BOUNDS = { x: 1.55, z: 1.6, bottom: -1, top: 1.4 };

export function formatMetric(value: number | null, metric: ParameterMetric): string {
  if (value == null) return '—';
  return metric === 'sharpe' ? value.toFixed(2) : `${(value * 100).toFixed(2)}%`;
}

export function metricScale(rows: ParameterRow[], metric: ParameterMetric) {
  const values = rows.flatMap((r) => r[metric] == null ? [] : [r[metric]!]);
  const lo = Math.min(0, ...values), hi = Math.max(0, ...values);
  const rawStep = (hi - lo || 1) / 5;
  const power = 10 ** Math.floor(Math.log10(rawStep));
  const step = [1, 2, 2.5, 5, 10].find((v) => v * power >= rawStep)! * power;
  const min = Math.floor(lo / step) * step;
  const max = Math.ceil((hi || step) / step) * step;
  const ticks = Array.from({ length: Math.round((max - min) / step) + 1 }, (_, i) => min + i * step);
  return { min, max, ticks };
}

export function spacePoints(data: ParameterResults, metric: ParameterMetric): SpacePoint[] {
  const { min, max } = metricScale(data.rows, metric);
  const firstN = data.ns[0], nSpan = data.ns[data.ns.length - 1] - firstN || 1;
  const products = new Map(data.products.map((p, i) => [p.id, i]));
  return data.rows.flatMap((row) => row[metric] == null ? [] : [{
    row,
    world: [
      -BOUNDS.x + (row.n - firstN) / nSpan * BOUNDS.x * 2,
      BOUNDS.bottom + (row[metric]! - min) / (max - min) * (BOUNDS.top - BOUNDS.bottom),
      -BOUNDS.z + products.get(row.product)! / Math.max(1, data.products.length - 1) * BOUNDS.z * 2,
    ] as Vec3,
  }]);
}

/** 只连接相邻的已有观测；缺少任何顶点的网格留空。 */
export function surfaceFacets(data: ParameterResults, metric: ParameterMetric) {
  const points = new Map(spacePoints(data, metric).map((p) => [`${p.row.product}/${p.row.n}`, p]));
  const facets: { vertices: Vec3[]; value: number; light: number }[] = [];
  for (let j = 0; j < data.products.length - 1; j++) {
    for (let i = 0; i < data.ns.length - 1; i++) {
      const a = points.get(`${data.products[j].id}/${data.ns[i]}`);
      const b = points.get(`${data.products[j].id}/${data.ns[i + 1]}`);
      const c = points.get(`${data.products[j + 1].id}/${data.ns[i + 1]}`);
      const d = points.get(`${data.products[j + 1].id}/${data.ns[i]}`);
      if (!a || !b || !c || !d) continue;
      for (const triangle of [[a, b, c], [a, c, d]]) {
        const [p, q, r] = triangle.map((v) => v.world);
        const u = q.map((v, k) => v - p[k]), v = r.map((value, k) => value - p[k]);
        const normal = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
        const lighting = Math.abs((-.3 * normal[0] + .85 * normal[1] - .4 * normal[2]) / Math.hypot(...normal));
        facets.push({ vertices: [p, q, r], value: triangle.reduce((sum, point) => sum + point.row[metric]!, 0) / 3, light: .65 + .35 * lighting });
      }
    }
  }
  return facets;
}

export function surfaceColor(color: string, value: number, min: number, max: number, light = 1): string {
  const level = (value - min) / (max - min), white = Math.max(0, (level - .65) / .35) * .55;
  const rgb = [1, 3, 5].map((offset) => {
    const channel = parseInt(color.slice(offset, offset + 2), 16);
    return Math.round((channel * (.28 + .72 * level) * (1 - white) + 245 * white) * light);
  });
  return `rgb(${rgb.join(',')})`;
}

export function projection(width: number, height: number, camera: Camera) {
  const scale = Math.min(width / 6.8, height / 5.6) * camera.zoom;
  const cy = Math.cos(camera.yaw), sy = Math.sin(camera.yaw);
  const cp = Math.cos(camera.pitch), sp = Math.sin(camera.pitch);
  return ([x, y, z]: Vec3) => {
    const rx = x * cy + z * sy, rz = -x * sy + z * cy;
    const ry = y * cp + rz * sp, depth = -y * sp + rz * cp;
    const perspective = 8 / (8 + depth);
    return { x: width * .5 + camera.panX + rx * scale * perspective,
      y: height * .48 + camera.panY - ry * scale * perspective, depth };
  };
}

const { x: X, z: Z, bottom: L, top: H } = BOUNDS;
export const BOX_EDGES: [Vec3, Vec3][] = [
  [[-X, L, -Z], [X, L, -Z]], [[X, L, -Z], [X, L, Z]], [[X, L, Z], [-X, L, Z]], [[-X, L, Z], [-X, L, -Z]],
  [[-X, H, -Z], [X, H, -Z]], [[X, H, -Z], [X, H, Z]], [[X, H, Z], [-X, H, Z]], [[-X, H, Z], [-X, H, -Z]],
  [[-X, L, -Z], [-X, H, -Z]], [[X, L, -Z], [X, H, -Z]], [[X, L, Z], [X, H, Z]], [[-X, L, Z], [-X, H, Z]],
];

export const matchesFocus = (row: ParameterRow, focus: Focus) =>
  (focus.n == null || row.n === focus.n) && (focus.product == null || row.product === focus.product);

/** 当前指标在全部 N 上的有效观测均值：低值靠近 N 轴，高值远离 N 轴。 */
export function orderProducts(data: ParameterResults, metric: ParameterMetric): ParameterResults {
  const means = new Map(data.products.map((product) => {
    const values = data.rows.filter((r) => r.product === product.id && r[metric] != null).map((r) => r[metric]!);
    return [product.id, values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : Infinity];
  }));
  return { ...data, products: [...data.products].sort((a, b) => means.get(a.id)! - means.get(b.id)!) };
}

export function sliceNavigation(data: ParameterResults, focus: Focus) {
  const byProduct = focus.product != null;
  const keys = byProduct ? data.products.map((p) => p.id) : data.ns.map(String);
  const index = keys.indexOf(byProduct ? focus.product! : String(focus.n));
  const at = (i: number): Focus | null => i < 0 || i >= keys.length ? null
    : byProduct ? { product: keys[i], n: null } : { product: null, n: Number(keys[i]) };
  return { index, count: keys.length, previous: index < 0 ? null : at(index - 1), next: index < 0 ? null : at(index + 1) };
}

export function pointColor(color: string, value: number, min: number, max: number): string {
  const amount = .48 + .52 * (value - min) / (max - min);
  const rgb = [1, 3, 5].map((offset) => Math.round(parseInt(color.slice(offset, offset + 2), 16) * amount));
  return `rgb(${rgb.join(',')})`;
}
