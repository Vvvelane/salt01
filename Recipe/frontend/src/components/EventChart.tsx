import { useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent, type ReactNode } from 'react';
import type { EventBar, EventDetail } from '../types';
import { useLanguage } from '../i18n';
import { EVENT_RAIL_HEIGHT, EventStageRail, type StageOnRail } from './EventStageRail';

export type EventDomain = { lo: number; hi: number };
type Props = { detail: EventDetail; view: string; domain: EventDomain; onDomain: (domain: EventDomain) => void };
type Hover = { k: number; x: number; y: number };

/**
 * 观察周期与显示密度：
 * - rank：1 分钟，全部标记与文字，同一分钟内的标记按假设顺序横向错位；
 * - full：3–15 分钟，一根 K 线含多分钟，标记画在所在 K 线中心，线与文字全部保留；
 * - lines：30 / 60 分钟，冻结边界只覆盖事件日少数几根 K 线，图内说明文字会互相遮挡，只留线、①–④ 标记与右侧数值；
 * - minimal：日线，Cycle、触发和 Label 节点进入独立的交易日时间线，图内显示冻结边界、Label 障碍和换月。
 */
export type DetailLevel = 'rank' | 'full' | 'lines' | 'minimal';
export const TIMEFRAMES: { id: string; zh: string; en: string; level: DetailLevel }[] = [
  { id: '1', zh: '1分', en: '1m', level: 'rank' }, { id: '3', zh: '3分', en: '3m', level: 'full' },
  { id: '5', zh: '5分', en: '5m', level: 'full' }, { id: '10', zh: '10分', en: '10m', level: 'full' },
  { id: '15', zh: '15分', en: '15m', level: 'full' }, { id: '30', zh: '30分', en: '30m', level: 'lines' },
  { id: '60', zh: '60分', en: '60m', level: 'lines' }, { id: '1d', zh: '日', en: '1D', level: 'minimal' },
];
export const levelOf = (tf: string): DetailLevel => TIMEFRAMES.find((f) => f.id === tf)?.level ?? 'rank';

const W = 1200, LEFT = 78, RIGHT = 158, TOP = 34, MAIN_H = 390, GAP = 38, SUB_H = 140, BOTTOM = 34;
const SUB_TOP = TOP + MAIN_H + GAP;
const HEIGHT = SUB_TOP + SUB_H + BOTTOM;
const PLOT_W = W - LEFT - RIGHT;
const MAX_CANDLES = 700;
const MIN_SPAN = 12;

export const fmt = (v: number | null | undefined, digits = 2) => (v == null ? '—' : Number(v).toLocaleString('en-US', { maximumFractionDigits: digits }));
export const signed = (v: number | null | undefined) => (v == null ? '—' : v > 0 ? `+${v}` : v < 0 ? `−${Math.abs(v)}` : '0');
const signedNum = (v: number | null | undefined) => (v == null ? '—' : `${v >= 0 ? '+' : '−'}${fmt(Math.abs(v))}`);
/** 同一分钟内的逻辑点按 rank 横向错位，只表示假设顺序，不是真实时间。 */
const rankShift = (rank: number | null | undefined, step: number) => ((rank ?? 0) - 1.5) * Math.min(step * 0.22, 6);
const clampDomain = (lo: number, span: number, total: number): EventDomain => {
  const s = Math.min(total, Math.max(Math.min(MIN_SPAN, total), span));
  const start = Math.max(0, Math.min(total - s, Math.round(lo)));
  return { lo: start, hi: start + s };
};

function spread<T extends { y: number }>(items: T[], gap = 13): T[] {
  const out = [...items].sort((a, b) => a.y - b.y);
  for (let k = 1; k < out.length; k++) if (out[k].y - out[k - 1].y < gap) out[k] = { ...out[k], y: out[k - 1].y + gap };
  return out;
}

export function EventChart({ detail, view, domain, onDomain }: Props) {
  const { t } = useLanguage();
  const surface = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const drag = useRef<{ x: number; domain: EventDomain } | null>(null);
  const [hover, setHover] = useState<Hover | null>(null);
  const { bars, plan: pl, label: lab, trigger: tr } = detail;
  const level = levelOf(detail.tf);
  const showText = level === 'rank' || level === 'full', showValues = level !== 'minimal', minimal = level === 'minimal';
  const railSpace = minimal ? EVENT_RAIL_HEIGHT : 0;
  const mainTop = TOP + railSpace, subTop = SUB_TOP + railSpace, height = HEIGHT + railSpace;
  const { lo, hi } = domain;
  const step = PLOT_W / Math.max(1, hi - lo);
  const shift = (rank: number | null | undefined) => (level === 'rank' ? rankShift(rank, step) : 0);
  const X = (i: number) => LEFT + (i - lo + 0.5) * step;
  const inView = (i: number | null | undefined): i is number => i != null && i >= lo && i < hi;
  const clampX = (x: number) => Math.max(LEFT, Math.min(W - RIGHT, x));
  const raw = view !== 'adj';
  const pick = (b: EventBar): [number, number, number, number] => (raw ? [b.ro, b.rh, b.rl, b.rc] : [b.o ?? NaN, b.h ?? NaN, b.l ?? NaN, b.c ?? NaN]);
  const visible = useMemo(() => bars.slice(lo, hi).filter((b) => !raw || b.k === view), [bars, lo, hi, raw, view]);
  const labelEnd = lab.vertical_i ?? lab.t1_i ?? bars.length - 1;

  const ys = visible.flatMap((b) => [pick(b)[1], pick(b)[2]]).filter(Number.isFinite);
  if (!raw) {
    if (pl.day_end_i >= lo && pl.day_start_i < hi) ys.push(pl.upper, pl.lower);
    if (lab.upper != null && lab.lower != null && lab.start_i != null && labelEnd >= lo && lab.start_i < hi) ys.push(lab.upper, lab.lower);
  }
  let ymin = ys.length ? Math.min(...ys) : 0, ymax = ys.length ? Math.max(...ys) : 1;
  const pad = Math.max((ymax - ymin) * 0.06, Math.abs(ymax) * 0.0005);
  ymin -= pad; ymax += pad;
  const Y = (v: number) => mainTop + ((ymax - v) / (ymax - ymin)) * MAIN_H;
  const sMax = Math.max(1e-9, ...visible.flatMap((b) => [Math.abs(b.sp ?? 0), Math.abs(b.sn ?? 0), b.H ?? 0])) * 1.08;
  const SY = (v: number) => subTop + SUB_H / 2 - (v / sMax) * (SUB_H / 2);

  // React 的 wheel 监听是 passive，无法阻止页面滚动；注册一次原生监听并转给最新一次渲染的处理函数
  const wheel = useRef<(e: WheelEvent) => void>(() => {});
  wheel.current = (e: WheelEvent) => {
    const m = svgRef.current?.getScreenCTM();
    if (!m) return;
    const x = new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse()).x;
    const span = hi - lo;
    const next = Math.round(span * Math.exp(Math.max(-1, Math.min(1, e.deltaY * 0.002))));
    const anchor = Math.max(0, Math.min(1, (x - LEFT) / PLOT_W));
    onDomain(clampDomain(lo + (span - next) * anchor, next, bars.length));
  };
  useEffect(() => {
    const node = surface.current;
    if (!node) return;
    const handler = (e: WheelEvent) => { e.preventDefault(); wheel.current(e); };
    node.addEventListener('wheel', handler, { passive: false });
    return () => node.removeEventListener('wheel', handler);
  }, []);

  function pointerMove(e: ReactPointerEvent<HTMLDivElement>) {
    const m = svgRef.current?.getScreenCTM();
    if (!m) return;
    if (drag.current) {
      const span = drag.current.domain.hi - drag.current.domain.lo;
      const shift = Math.round(-(e.clientX - drag.current.x) / (step * m.a));
      onDomain(clampDomain(drag.current.domain.lo + shift, span, bars.length));
      return;
    }
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse());
    if (p.x < LEFT || p.x > W - RIGHT || p.y < mainTop || p.y > subTop + SUB_H) { setHover(null); return; }
    const rect = surface.current!.getBoundingClientRect();
    setHover({ k: Math.max(lo, Math.min(hi - 1, lo + Math.floor((p.x - LEFT) / step))), x: e.clientX - rect.left, y: e.clientY - rect.top });
  }

  const nodes: ReactNode[] = [];
  const back: ReactNode[] = [];
  const front: ReactNode[] = [];
  const sub: ReactNode[] = [];

  // Cycle 区间（主图与副图同一区间）与交易日分隔
  for (const c of detail.cycles) {
    if (minimal && !c.is_event_cycle) continue; // 日线窗口跨几十个 Cycle，只画事件所在的一个
    const s = Math.max(c.start_i ?? 0, lo), e = Math.min(c.end_i ?? bars.length - 1, hi - 1);
    if (s > e) continue;
    const x = clampX(X(s) - step / 2), x2 = clampX(X(e) + step / 2);
    back.push(<rect key={`cy${c.id}`} x={x} y={mainTop} width={Math.max(1, x2 - x)} height={subTop + SUB_H - mainTop} className={`ev-cycle${c.is_event_cycle ? ' event' : ''}`} />);
    if (showText && x2 - x > 90) front.push(<text key={`cyt${c.id}`} x={x + 4} y={subTop - 10} className="ev-tag muted">{`C${c.id} · H ${fmt(c.h, 1)}`}</text>);
  }
  let lastLabel = -1e9;
  for (let k = Math.max(lo, 1); k < hi; k++) {
    if (bars[k].d === bars[k - 1].d) continue;
    const x = X(k) - step / 2;
    if (!minimal) back.push(<line key={`d${k}`} x1={x} x2={x} y1={mainTop} y2={subTop + SUB_H} className="ev-day" />);
    if (x - lastLabel > 84) { front.push(<text key={`dt${k}`} x={x + 3} y={height - 12} className="axis-label">{bars[k].d}</text>); lastLabel = x; }
  }
  for (let n = 0; n <= 5; n++) {
    const v = ymax - (n * (ymax - ymin)) / 5;
    back.push(<line key={`g${n}`} x1={LEFT} x2={W - RIGHT} y1={Y(v)} y2={Y(v)} className="grid-line" />);
    front.push(<text key={`gt${n}`} x={LEFT - 8} y={Y(v) + 4} className="axis-label" textAnchor="end">{fmt(v, 1)}</text>);
  }
  front.push(<text key="cap" x={LEFT} y={TOP - 12} className="axis-caption">{raw ? `PRICE · ${t('原始', 'RAW')} ${view}` : `PRICE · ${detail.coordinate.anchor_contract}`}</text>);
  front.push(<text key="capsub" x={W - RIGHT + 8} y={subTop - 10} className="axis-caption">{t('SUM 状态 · 价格点', 'SUM STATE · POINTS')}</text>);

  // K 线：宽视野合并绘制，游标仍读原始 bar
  const stride = Math.max(1, Math.ceil(visible.length / MAX_CANDLES));
  const candleW = Math.max(0.8, Math.min(14, step * stride * 0.7));
  for (let s = 0; s < visible.length; s += stride) {
    const g = visible.slice(s, s + stride);
    const o = pick(g[0])[0], c = pick(g[g.length - 1])[3];
    const h = Math.max(...g.map((b) => pick(b)[1])), l = Math.min(...g.map((b) => pick(b)[2]));
    if (![o, h, l, c].every(Number.isFinite)) continue;
    const x = (X(g[0].i) + X(g[g.length - 1].i)) / 2, cls = c >= o ? 'up' : 'down';
    nodes.push(<g key={`c${g[0].i}`}><line x1={x} x2={x} y1={Y(h)} y2={Y(l)} className={cls} /><rect x={x - candleW / 2} y={Math.min(Y(o), Y(c))} width={candleW} height={Math.max(1.2, Math.abs(Y(o) - Y(c)))} className={`${cls}-fill`} /></g>);
  }

  // 日线视图：15 分钟收盘连线，一天占一格（宽 step），按收盘在当日 1min 中的位置摆放；原始视图只连所选合约
  if (detail.close15.length) {
    let d = '', pen = false;
    for (const p of detail.close15) {
      const v = raw ? p.rc : p.c;
      if (p.i < lo || p.i >= hi || (raw && p.k !== view) || v == null) { pen = false; continue; }
      d += `${pen ? 'L' : 'M'}${(X(p.i) - step / 2 + p.f * step).toFixed(1)},${Y(v).toFixed(1)}`;
      pen = true;
    }
    nodes.push(<path key="close15-line" d={d} className="ev-close15" />);
  }

  // 换月参考点 r⁻：r⁻ 及以前属于旧合约段
  for (const r of detail.rolls) {
    if (!inView(r.i)) continue;
    const x = X(r.i) + step / 2;
    back.push(<line key={`r${r.i}`} x1={x} x2={x} y1={mainTop} y2={subTop + SUB_H} className="ev-roll" />);
    if (showText) front.push(<text key={`rt${r.i}`} x={x + 4} y={mainTop + 12} className="ev-tag roll">{`${r.old}→${r.new}  G ${signedNum(r.gap)}`}</text>);
  }

  const marker = (key: string, x: number, y: number, num: string, cls: string, shape: 'circle' | 'tri' = 'circle', dir = 1) => {
    if (shape === 'tri') {
      const d = dir > 0 ? -1 : 1;
      nodes.push(<g key={key}><path d={`M${x},${y} l-8,${-d * 12.8} l16,0 z`} className={`ev-marker ${cls}`} /><text x={x} y={y - d * 8.8} className="ev-num">{num}</text></g>);
    } else {
      nodes.push(<g key={key}><circle cx={x} cy={y} r={8} className={`ev-marker ${cls}`} /><text x={x} y={y} className="ev-num">{num}</text></g>);
    }
  };
  const right: { y: number; text: string; cls: string }[] = [];
  if (!raw) {
    const x1 = X(pl.day_start_i) - step / 2, x2 = X(pl.day_end_i) + step / 2;
    const xf = pl.asof_i != null ? X(pl.asof_i) + step / 2 : null;
    const xa = tr.anchor_i != null ? X(tr.anchor_i) + step / 2 : LEFT;
    // ① → ②：触发一侧的锚点价（A⁺ / A⁻）横向连到冻结时点，U / L = 锚点 ± H
    if (!minimal && xf != null) nodes.push(<line key="link" x1={xa} x2={xf} y1={Y(tr.anchor)} y2={Y(tr.anchor)} className="ev-link" />);
    if (!minimal && xf != null && inView(pl.asof_i)) {
      const yf = mainTop + MAIN_H - 18;
      nodes.push(<line key="freeze" x1={xf} x2={xf} y1={mainTop} y2={mainTop + MAIN_H} className="ev-freeze" />);
      marker('m2', xf, yf, '2', 'plan');
      if (showText) nodes.push(<text key="freezet" x={xf + 12} y={yf + 4} className="ev-tag plan">{`${t('冻结', 'Frozen')} ${pl.plan_asof.slice(5)} · ${t('发布', 'published')} ${pl.published_at.slice(11)}`}</text>);
    }
    if (x2 >= LEFT && x1 <= W - RIGHT) {
      [pl.upper, pl.lower].forEach((v, n) => nodes.push(<line key={`ul${n}`} x1={x1} x2={x2} y1={Y(v)} y2={Y(v)} className="ev-plan" />));
      right.push({ y: Y(pl.upper), text: `U ${fmt(pl.upper, 1)}  H ${fmt(pl.h, 1)}`, cls: 'plan' }, { y: Y(pl.lower), text: `L ${fmt(pl.lower, 1)}`, cls: 'plan' });
    }
    if (!minimal && inView(tr.anchor_i)) marker('m1', xa, Y(tr.anchor), '1', 'plan');
    if (lab.upper != null && lab.lower != null && lab.start_i != null) {
      const xs = X(lab.start_i) + shift(lab.start_rank), xe = X(labelEnd) + (lab.vertical_i != null ? shift(lab.vertical_rank) : step / 2);
      [lab.upper, lab.lower].forEach((v, n) => nodes.push(<line key={`b${n}`} x1={xs} x2={xe} y1={Y(v)} y2={Y(v)} className="ev-barrier" />));
      right.push({ y: Y(lab.upper), text: `Upper ${fmt(lab.upper, 1)}`, cls: 'label' }, { y: Y(lab.lower), text: `Lower ${fmt(lab.lower, 1)}`, cls: 'label' });
      if (inView(lab.vertical_i)) {
        const xv = X(lab.vertical_i) + shift(lab.vertical_rank);
        nodes.push(<line key="vb" x1={xv} x2={xv} y1={mainTop} y2={mainTop + MAIN_H} className="ev-vertical" />);
        if (showText) nodes.push(<text key="vbt" x={xv - 4} y={mainTop + MAIN_H - 8} className="ev-tag label" textAnchor="end">{`${t('垂直障碍', 'Vertical barrier')} ${lab.vertical_day}`}</text>);
      }
    }
    if (!minimal && inView(tr.i) && tr.price != null) {
      const xt = X(tr.i) + shift(tr.rank);
      if (!minimal) nodes.push(<line key="lvl" x1={xt - 12} x2={xt + 12} y1={Y(tr.level)} y2={Y(tr.level)} className="ev-plan" />);
      marker('m3', xt, Y(tr.price), '3', 'trigger', 'tri', tr.direction);
    }
    if (!minimal && inView(lab.t1_i) && lab.t1_price != null) {
      const x = X(lab.t1_i) + shift(lab.t1_rank), y = Y(lab.t1_price), edge = x > W - RIGHT - 170;
      marker('m4', x, y, '4', 'label');
      if (showText) nodes.push(<text key="m4t" x={edge ? x - 12 : x + 12} y={y - 12} className="ev-tag label" textAnchor={edge ? 'end' : 'start'}>{`y = ${signed(lab.y)} · ${touchText(lab.touch, t)}`}</text>);
    }
  }
  if (showValues) for (const r of spread(right)) front.push(<text key={`rt-${r.text}`} x={W - RIGHT + 8} y={r.y + 4} className={`ev-tag ${r.cls}`}>{r.text}</text>);

  // 副图：S⁺ / S⁻ 与 ±H（价格点，与主图纵轴分离）
  const line = (key: 'sp' | 'sn' | 'H', sign = 1) => {
    let d = '', pen = false;
    for (const b of visible) {
      const v = b[key];
      if (v == null) { pen = false; continue; }
      d += `${pen ? 'L' : 'M'}${X(b.i).toFixed(1)},${SY(sign * v).toFixed(1)}`;
      pen = true;
    }
    return d;
  };
  sub.push(<line key="z" x1={LEFT} x2={W - RIGHT} y1={SY(0)} y2={SY(0)} className="grid-line" />,
    <path key="h+" d={line('H')} className="ev-h" />, <path key="h-" d={line('H', -1)} className="ev-h" />,
    <path key="sp" d={line('sp')} className="ev-spos" />, <path key="sn" d={line('sn')} className="ev-sneg" />);
  for (const [n, ev] of detail.internal.entries()) {
    if (!inView(ev.i) || bars[ev.i].sp == null) continue; // 只标在已重放 S 的 K 线上
    const v = ev.direction > 0 ? ev.s_pos : ev.s_neg;
    sub.push(<circle key={`ie${n}`} cx={X(ev.i)} cy={SY(Math.max(-sMax, Math.min(sMax, v)))} r={4.5} className={`ev-marker ${ev.direction > 0 ? 'plan' : 'label'}`} />);
  }
  const last = [...visible].reverse().find((b) => b.sp != null && b.sn != null && b.H != null);
  if (last && showValues) {
    const items = [{ y: SY(last.sp!), text: 'S⁺', cls: 'spos' }, { y: SY(last.sn!), text: 'S⁻', cls: 'sneg' }, { y: SY(last.H!), text: `+H ${fmt(last.H, 1)}`, cls: 'muted' }, { y: SY(-last.H!), text: '−H', cls: 'muted' }];
    for (const r of spread(items, 11)) front.push(<text key={`s-${r.text}`} x={W - RIGHT + 8} y={r.y + 4} className={`ev-tag ${r.cls}`}>{r.text}</text>);
  }
  front.push(<text key="s0" x={LEFT - 8} y={SY(0) + 4} className="axis-label" textAnchor="end">0</text>);

  const rail: StageOnRail[] = [];
  if (minimal) {
    const cycle = detail.cycles.find(c => c.is_event_cycle);
    const stages = [
      ['start', cycle?.start_i, cycle?.start_time],
      ['trigger', tr.i, tr.time],
      ['entry', lab.start_i, lab.start_time ?? tr.time],
      ['outcome', lab.t1_i, lab.t1_time],
    ] as const;
    for (const [kind, i, time] of stages) {
      if (inView(i) && time) rail.push({ kind, x:X(i), day:bars[i].d, time });
    }
  }
  const hb = hover ? bars[hover.k] : undefined;
  return (
    <div ref={surface} className="ev-chart chart-wrap" onPointerMove={pointerMove}
      onPointerDown={(e) => { if (e.button !== 0) return; drag.current = { x: e.clientX, domain }; e.currentTarget.setPointerCapture(e.pointerId); setHover(null); }}
      onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }}
      onPointerLeave={() => { if (!drag.current) setHover(null); }} onDoubleClick={() => onDomain({ lo: 0, hi: bars.length })}>
      <svg ref={svgRef} viewBox={`0 0 ${W} ${height}`} role="img" aria-label={`${detail.event_id} ${t('价格过程', 'price process')}`}>
        <defs>
          <clipPath id="ev-clip-main"><rect x={LEFT} y={mainTop} width={PLOT_W} height={MAIN_H} /></clipPath>
          <clipPath id="ev-clip-sub"><rect x={LEFT} y={subTop} width={PLOT_W} height={SUB_H} /></clipPath>
        </defs>
        {minimal && <EventStageRail stages={rail} left={LEFT} right={W-RIGHT} top={TOP-4}/>}
        <g>{back}</g>
        <g clipPath="url(#ev-clip-main)">{nodes}</g>
        <g clipPath="url(#ev-clip-sub)">{sub}</g>
        <g>{front}</g>
        {hb && <line x1={X(hb.i)} x2={X(hb.i)} y1={mainTop} y2={subTop + SUB_H} className="ev-cross" />}
      </svg>
      {hb && hover && <EventTooltip bar={hb} detail={detail} x={hover.x} y={hover.y} width={surface.current?.clientWidth ?? 0} />}
    </div>
  );
}

export function touchText(touch: string | null | undefined, t: (zh: string, en?: string) => string) {
  if (touch === 'upper') return t('先触及 Upper', 'upper first');
  if (touch === 'lower') return t('先触及 Lower', 'lower first');
  if (touch === 'vertical') return t('垂直到期', 'vertical expiry');
  return '—';
}

function EventTooltip({ bar: b, detail, x, y, width }: { bar: EventBar; detail: EventDetail; x: number; y: number; width: number }) {
  const { t } = useLanguage();
  const { plan: pl, label: lab, trigger: tr } = detail;
  const minute = detail.tf === '1';
  const marks: string[] = [];
  if (tr.anchor_i === b.i) marks.push(`① ${t('参考点', 'Reference')} ${tr.direction > 0 ? 'A⁺' : 'A⁻'} ${fmt(tr.anchor)}`);
  if (pl.asof_i === b.i) marks.push(t('② 冻结计划数据截止于本根 bar 结束', '② Frozen plan uses data up to this bar end'));
  if (tr.i === b.i) marks.push(`③ ${t('触发 · Label 起点', 'Trigger · label start')}: ${tr.time} rank ${tr.rank} ${tr.field} · P_ref ${fmt(lab.reference_price)}`);
  if (lab.t1_i === b.i) marks.push(`④ ${touchText(lab.touch, t)}: ${lab.t1_time} rank ${lab.t1_rank} ${lab.t1_point} · ${t('退出价', 'exit')} ${fmt(lab.t1_price)}`);
  if (lab.vertical_i === b.i) marks.push(!minute ? t('垂直障碍在本根 K 线内', 'Vertical barrier inside this candle') : lab.vertical_rank === 0 ? t('垂直障碍：本根 open', 'Vertical barrier: this open') : t('垂直障碍：本根 close', 'Vertical barrier: this close'));
  for (const r of detail.rolls) if (r.i === b.i) marks.push(`${t('换月参考点', 'Roll reference')} r⁻: ${r.old} ${fmt(r.ref_old)} / ${r.new} ${fmt(r.ref_new)}`);
  const row = (k: string, v: string) => <div className="ev-tip-row"><span>{k}</span><strong>{v}</strong></div>;
  const left = x + 18 + 360 > width ? x - 378 : x + 18;
  return (
    <div className="ev-tooltip" style={{ left, top: y + 14 }}>
      <div><strong>{minute ? b.t : `${b.t} – ${b.te.slice(11)}`}</strong>  {t('交易日', 'Trading day')} {b.d}{minute ? '' : ` · ${b.n} × 1min`}</div>
      <div>{`${b.k} · ${t('段', 'segment')} ${b.seg} · ${t('偏移', 'offset')} ${signedNum(b.off)}`}{b.ss ? ` · ${t('Session 首根', 'session open')}` : ''}</div>
      <hr />
      {row('O H L C', `${fmt(b.o)}  ${fmt(b.h)}  ${fmt(b.l)}  ${fmt(b.c)}`)}
      {b.off ? row(`${t('原始', 'Raw')} ${b.k}`, `${fmt(b.ro)}  ${fmt(b.rh)}  ${fmt(b.rl)}  ${fmt(b.rc)}`) : null}
      {minute && row(t('分钟内假设顺序', 'Assumed intraminute order'), b.dn ? 'O → H → L → C' : 'O → L → H → C')}
      {row('Volume', fmt(b.v, 0))}
      <hr />
      {row('S⁺ / S⁻', `${fmt(b.sp)} / ${fmt(b.sn)}`)}
      {row('H · Cycle', `${fmt(b.H)} · ${b.cy >= 0 ? `C${b.cy}` : '—'}`)}
      {marks.length > 0 && <><hr />{marks.map((m) => <div key={m}>{m}</div>)}<div className="ev-tip-note">{minute ? t('rank 为分钟内逻辑顺序，非真实成交时间', 'rank is the assumed intraminute order, not a real trade time') : t('合并 K 线：标记画在所在 K 线中心，分钟内顺序看 1 分钟视图', 'Merged candle: markers sit at the candle centre; see the 1m view for intraminute order')}</div></>}
    </div>
  );
}
