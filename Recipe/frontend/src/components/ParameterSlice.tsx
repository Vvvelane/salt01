import { useEffect, useId, useMemo, useRef, useState, type PointerEvent } from 'react';
import { useLanguage } from '../i18n';
import type { ParameterMetric, ParameterResults, ParameterRow } from '../types';
import { SearchChoice, Stepper } from './ResearchControls';
import { METRICS, formatMetric, metricScale, sliceNavigation, type Focus } from './parameter-space';

type Domain = { lo: number; hi: number };
type Props = { data: ParameterResults; metric: ParameterMetric; focus: Focus; onBack: () => void; onNavigate: (focus: Focus) => void; onAll: () => void; onStep: (direction: -1 | 1) => void };

/** 从三维空间抽取一条真实截面，支持水平放大、平移与逐点查看。 */
export function ParameterSlice({ data, metric, focus, onBack, onNavigate, onAll, onStep }: Props) {
  const { t } = useLanguage();
  const byProduct = focus.product != null;
  const keys = byProduct ? data.ns.map(String) : data.products.map((p) => p.id);
  const rows = useMemo(() => {
    const selected = data.rows.filter((r) => byProduct ? r.product === focus.product : r.n === focus.n);
    const order = new Map(keys.map((key, i) => [key, i]));
    return selected.sort((a, b) => order.get(byProduct ? String(a.n) : a.product)! - order.get(byProduct ? String(b.n) : b.product)!);
  }, [data, focus.product, focus.n]);
  const lookup = new Map(rows.map((r) => [byProduct ? String(r.n) : r.product, r]));
  const last = Math.max(1, keys.length - 1);
  const [domain, setDomain] = useState<Domain>({ lo: 0, hi: last });
  const [hover, setHover] = useState<number | null>(null);
  const [pinned, setPinned] = useState<number | null>(null);
  const [size, setSize] = useState({ width: 1040, height: 500 });
  const holder = useRef<HTMLDivElement>(null);
  const svg = useRef<SVGSVGElement>(null);
  const drag = useRef<{ x: number; domain: Domain; moved: boolean } | null>(null);
  const clip = useId();
  const meta = METRICS.find((m) => m.key === metric)!;
  const products = new Map(data.products.map((p) => [p.id, p]));
  const product = products.get(focus.product ?? '');
  const navigation = sliceNavigation(data, focus);
  const current = hover ?? pinned;
  const inspected = current == null ? null : lookup.get(keys[current]);
  const visibleRows = rows.filter((r) => {
    const i = keys.indexOf(byProduct ? String(r.n) : r.product);
    return i >= Math.floor(domain.lo) && i <= Math.ceil(domain.hi);
  });
  const scale = metricScale(visibleRows, metric);
  const pad = { left: size.width < 500 ? 62 : 80, right: 28, top: 46, bottom: 64 };
  const plotWidth = Math.max(1, size.width - pad.left - pad.right), plotHeight = size.height - pad.top - pad.bottom;
  const x = (i: number) => pad.left + (i - domain.lo) / (domain.hi - domain.lo) * plotWidth;
  const y = (v: number) => pad.top + (scale.max - v) / (scale.max - scale.min) * plotHeight;
  const point = (i: number) => lookup.get(keys[i]);
  const label = (i: number) => byProduct ? `N${keys[i]}` : products.get(keys[i])!.code;
  const bound = (lo: number, span: number): Domain => {
    const start = Math.max(0, Math.min(last - span, lo));
    return { lo: start, hi: start + span };
  };
  const zoom = (factor: number, fraction = .5) => setDomain((d) => {
    const span = d.hi - d.lo, next = Math.max(Math.min(2, last), Math.min(last, span * factor));
    return bound(d.lo + span * fraction - next * fraction, next);
  });
  const reset = () => { setDomain({ lo: 0, hi: last }); setHover(null); setPinned(null); };

  useEffect(() => { setDomain({ lo: 0, hi: last }); }, [byProduct, last]);
  useEffect(() => { setHover(null); setPinned(null); }, [focus.product, focus.n, metric]);
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      if (entry.contentRect.width && entry.contentRect.height) setSize({ width: entry.contentRect.width, height: entry.contentRect.height });
    });
    observer.observe(holder.current!);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    const element = holder.current!;
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      const fraction = Math.max(0, Math.min(1, (e.clientX - element.getBoundingClientRect().left - pad.left) / plotWidth));
      zoom(Math.exp(e.deltaY * .0018), fraction);
    };
    element.addEventListener('wheel', wheel, { passive: false });
    return () => element.removeEventListener('wheel', wheel);
  }, [plotWidth, pad.left, last]);

  let path = '', started = false;
  for (let i = 0; i < keys.length; i++) {
    const value = point(i)?.[metric];
    if (value == null) { started = false; continue; }
    path += `${started ? 'L' : 'M'}${x(i)},${y(value)}`; started = true;
  }
  const pointerX = (event: PointerEvent<SVGSVGElement>) => event.clientX - svg.current!.getBoundingClientRect().left;
  const pointerMove = (event: PointerEvent<SVGSVGElement>) => {
    const px = pointerX(event);
    if (drag.current && (Math.abs(event.clientX - drag.current.x) > 4 || drag.current.moved)) {
      drag.current.moved = true;
      const d = drag.current.domain, span = d.hi - d.lo;
      setDomain(bound(d.lo - (event.clientX - drag.current.x) / plotWidth * span, span));
      setHover(null);
    } else {
      setHover(px >= pad.left && px <= size.width - pad.right
        ? Math.max(0, Math.min(keys.length - 1, Math.round(domain.lo + (px - pad.left) / plotWidth * (domain.hi - domain.lo)))) : null);
    }
  };
  const title = byProduct ? `${product?.code} · ${t(product?.name ?? '', focus.product ?? '')}` : `N = ${focus.n}`;
  const selectedProduct = inspected ? products.get(inspected.product) : null;
  const tickEvery = Math.max(1, Math.ceil((domain.hi - domain.lo) / Math.max(3, plotWidth / 48)));
  const samples = rows.filter((r) => r[metric] != null).sort((a, b) => a[metric]! - b[metric]!);

  return <section className="ps-slice-view" style={{ '--metric-color': meta.color } as React.CSSProperties}>
    <header className="ps-slice-heading">
      <div><button className="ps-back" onClick={onBack}>← {t('返回三维空间', 'Back to 3D')}</button><span className="ps-panel-eyebrow">{t('二维截面', '2D SLICE')}</span>
        <h2>{title}<small>{t(meta.cn, meta.en)}</small></h2></div>
      <div className="ps-flat-navigation"><div className="ps-slice-stepper"><button aria-label={t('上一个切片', 'Previous slice')} disabled={!navigation.previous} onClick={() => onStep(-1)}>←</button>
        <span>{navigation.index + 1} / {navigation.count}</span><button aria-label={t('下一个切片', 'Next slice')} disabled={!navigation.next} onClick={() => onStep(1)}>→</button>
        <button onClick={onAll}>{t('返回全部', 'Show all')}</button></div>
      <div className="ps-slice-switch"><span>{t('切换截面', 'Change slice')}</span>{byProduct
        ? <SearchChoice label={t('切换截面', 'Change slice')} value={focus.product!} options={data.products.map(p => ({
          value: p.id, label: `${p.code} · ${t(p.name, p.id)}`, search: p.name,
        }))} onChange={product => onNavigate({ product, n: null })}/>
        : <Stepper label={t('切换截面', 'Change slice')} value={focus.n} options={data.ns.map(n => ({ value: n, label: `N = ${n}` }))}
          onChange={n => onNavigate({ product: null, n })}/>}</div></div>
    </header>
    <div className="ps-slice-body">
      <div className="ps-flat-stage">
        <div className="ps-chart-bar"><div className="ps-chart-title"><i />{t(meta.cn, meta.en)}<small>{byProduct ? t('随 N 变化', 'ACROSS N') : t('跨品种比较', 'ACROSS PRODUCTS')}</small></div>
          <div className="ps-view-controls"><button aria-label={t('缩小截面', 'Zoom out slice')} onClick={() => zoom(1.4)}>−</button><button aria-label={t('放大截面', 'Zoom in slice')} onClick={() => zoom(1 / 1.4)}>+</button><button onClick={reset}>{t('全部范围', 'Full range')}</button></div></div>
        <div ref={holder} className="ps-flat-viewport">
          <svg ref={svg} viewBox={`0 0 ${size.width} ${size.height}`} tabIndex={0} role="group" aria-label={t(`${title}的${meta.cn}二维截面`, `${title}: ${meta.en} slice`)}
            onPointerDown={(e) => { if (e.button !== 0) return; drag.current = { x: e.clientX, domain, moved: false }; e.currentTarget.setPointerCapture(e.pointerId); }}
            onPointerMove={pointerMove} onPointerUp={() => { if (drag.current && !drag.current.moved) setPinned(hover); drag.current = null; }}
            onPointerCancel={() => { drag.current = null; }} onPointerLeave={() => { if (!drag.current) setHover(null); }} onDoubleClick={reset}
            onKeyDown={(e) => {
              if (e.key === '+' || e.key === '=') { e.preventDefault(); zoom(1 / 1.4); }
              else if (e.key === '-') { e.preventDefault(); zoom(1.4); }
              else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault();
                if (e.shiftKey) setDomain(bound(domain.lo + (e.key === 'ArrowLeft' ? -1 : 1), domain.hi - domain.lo));
                else onStep(e.key === 'ArrowLeft' ? -1 : 1);
              }
              else if (e.key === '0') reset();
            }}>
            <defs><clipPath id={clip}><rect x={pad.left - 5} y={pad.top - 6} width={plotWidth + 10} height={plotHeight + 12} /></clipPath></defs>
            {scale.ticks.map((v, i) => <g key={i}><line x1={pad.left} x2={size.width - pad.right} y1={y(v)} y2={y(v)} className={Math.abs(v) < 1e-12 ? 'ps-zero-line' : 'ps-grid-line'} />
              <text x={pad.left - 14} y={y(v)} textAnchor="end" className="ps-tick">{formatMetric(v, metric)}</text></g>)}
            {keys.map((_, i) => i >= domain.lo && i <= domain.hi && (i % tickEvery === 0 || i === current || i === keys.length - 1) && <text key={i} x={x(i)} y={size.height - pad.bottom + 25} textAnchor="middle" className="ps-tick">{label(i)}</text>)}
            <g clipPath={`url(#${clip})`}>
              <path className="ps-flat-line" d={path} fill="none" stroke={meta.color} strokeWidth="2.2" />
              {keys.map((_, i) => { const value = point(i)?.[metric]; return value == null ? null : <circle key={i} cx={x(i)} cy={y(value)} r={current === i ? 5 : 3.4} fill={current === i ? '#f6eee1' : '#101c25'} stroke={meta.color} strokeWidth="1.6" />; })}
              {current != null && point(current)?.[metric] != null && <line x1={x(current)} x2={x(current)} y1={pad.top} y2={size.height - pad.bottom} className="ps-zero-line" />}
            </g>
            <text x={pad.left} y={22} className="ps-axis-label">{t(meta.cn, meta.en)}</text>
            <text x={size.width - pad.right} y={size.height - 12} textAnchor="end" className="ps-axis-label">{byProduct ? 'N' : t('品种', 'PRODUCT')}</text>
          </svg>
          {inspected && current != null && inspected[metric] != null && <div className="ps-point-tooltip" style={{ left: Math.max(8, Math.min(size.width - 185, x(current) + 16)), top: Math.max(8, Math.min(size.height - 86, y(inspected[metric]!) - 85)) }}>
            <span>{selectedProduct?.code} · N = {inspected.n}</span><strong>{formatMetric(inspected[metric], metric)}</strong><small>{t('点击保留数值', 'Click to pin values')}</small>
          </div>}
        </div>
        <div className="ps-chart-caption"><span>{t('← → 切片 · 滚轮或 + / − 放大 · 拖动平移', '← → to switch slices · Scroll or + / − to zoom · Drag to pan')}</span>
          <span>{label(Math.max(0, Math.ceil(domain.lo)))} — {label(Math.min(keys.length - 1, Math.floor(domain.hi)))}</span></div>
      </div>
      <aside className="ps-sidebar ps-flat-inspector">
        <div className="ps-inspector"><span className="ps-panel-eyebrow">{t('当前观察', 'POINT INSPECTOR')}</span>
          {inspected ? <><div className="ps-point-id"><strong>{selectedProduct?.code}</strong><span>N = {inspected.n}</span></div><p className="ps-product-name">{t(selectedProduct?.name ?? '', inspected.product)}</p>
            <dl>{METRICS.map((m) => <div key={m.key} className={m.key === metric ? 'is-current' : ''}><dt><i style={{ background: m.color }} />{t(m.cn, m.en)}</dt><dd>{formatMetric(inspected[m.key], m.key)}</dd></div>)}</dl>
          </> : <div className="ps-inspector-empty"><span aria-hidden="true">⌖</span><p>{t('悬停查看每一个点', 'Hover to inspect each point')}</p><small>{t('点击可保留数值，滚轮放大局部。', 'Click to pin values; scroll to inspect a smaller range.')}</small></div>}
        </div>
        <div className="ps-slice-range"><span className="ps-panel-eyebrow">{t('截面范围', 'SLICE RANGE')}</span>
          {samples.length > 0 && <dl><div><dt>{t('最高', 'High')}</dt><dd>{formatMetric(samples.at(-1)![metric], metric)}</dd></div><div><dt>{t('最低', 'Low')}</dt><dd>{formatMetric(samples[0][metric], metric)}</dd></div></dl>}
          <p>{byProduct ? t('固定品种，比较不同 N。', 'Fixed product, varying N.') : t('固定 N；品种按当前指标的跨 N 均值升序排列。', 'Fixed N; products ordered by their mean across all N.')}</p>
        </div>
      </aside>
    </div>
  </section>;
}
