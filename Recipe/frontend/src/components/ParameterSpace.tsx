import { memo, useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { useLanguage } from '../i18n';
import type { ParameterMetric, ParameterResults, ParameterRow } from '../types';
import { BOUNDS, BOX_EDGES, INITIAL_CAMERA, METRICS, formatMetric, matchesFocus, metricScale, orderProducts, pointColor, projection, sliceNavigation, spacePoints, surfaceFacets, surfaceColor, type Camera, type Focus, type Vec3 } from './parameter-space';

type Props = {
  data: ParameterResults;
  metric: ParameterMetric;
  focus: Focus;
  focusMode: 'product' | 'n';
  onFocus: (focus: Focus) => void;
  onInspect: (row: ParameterRow | null) => void;
  onPick: (row: ParameterRow) => void;
  onOpenSlice: () => void;
  onStep: (direction: -1 | 1) => void;
  onAll: () => void;
};

export const MetricCube = memo(function MetricCube({ data: source, metric }: { data: ParameterResults; metric: ParameterMetric }) {
  const data = useMemo(() => orderProducts(source, metric), [source, metric]);
  const color = METRICS.find((m) => m.key === metric)!.color;
  const points = spacePoints(data, metric);
  const scale = metricScale(data.rows, metric);
  const project = projection(260, 154, { ...INITIAL_CAMERA, zoom: 1.14, panY: 8 });
  return <svg className="ps-miniature" viewBox="0 0 260 154" aria-hidden="true">
    <g fill="none" stroke={color} strokeWidth=".7" opacity=".4">{BOX_EDGES.map(([a, b], i) => {
      const p = project(a), q = project(b); return <path key={i} d={`M${p.x},${p.y}L${q.x},${q.y}`} />;
    })}</g>
    {surfaceFacets(data, metric).map((f) => ({ ...f, projected: f.vertices.map(project) })).sort((a, b) => b.projected.reduce((s, p) => s + p.depth, 0) - a.projected.reduce((s, p) => s + p.depth, 0)).map((f, i) =>
      <polygon key={i} points={f.projected.map((p) => `${p.x},${p.y}`).join(' ')} fill={surfaceColor(color, f.value, scale.min, scale.max, f.light)} stroke={color} strokeWidth=".2" strokeOpacity=".18" />)}
    {points.map((p) => { const v = project(p.world); return <circle key={`${p.row.product}-${p.row.n}`} cx={v.x} cy={v.y} r=".65" fill={color} opacity=".4" />; })}
  </svg>;
});

export function ParameterSpace({ data, metric, focus, focusMode, onFocus, onInspect, onPick, onOpenSlice, onStep, onAll }: Props) {
  const { t } = useLanguage();
  const holder = useRef<HTMLDivElement>(null);
  const svg = useRef<SVGSVGElement>(null);
  const [size, setSize] = useState({ width: 1040, height: 610 });
  const [camera, setCamera] = useState<Camera>(INITIAL_CAMERA);
  const [hover, setHover] = useState<{ row: ParameterRow; x: number; y: number } | null>(null);
  const [dragging, setDragging] = useState(false);
  const stage = useRef<HTMLDivElement>(null);
  const [fullscreen, setFullscreen] = useState(false);
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const gesture = useRef({ x: 0, y: 0, moved: false, pan: false });
  const inspect = useRef(onInspect); inspect.current = onInspect;
  const meta = METRICS.find((m) => m.key === metric)!;
  const scale = useMemo(() => metricScale(data.rows, metric), [data, metric]);
  const points = useMemo(() => spacePoints(data, metric), [data, metric]);
  const facets = useMemo(() => surfaceFacets(data, metric), [data, metric]);
  const project = useMemo(() => projection(size.width, size.height, camera), [size, camera]);
  const projected = useMemo(() => points.map((p) => ({ ...p, ...project(p.world) })).sort((a, b) => b.depth - a.depth), [points, project]);
  const projectedFacets = useMemo(() => facets.map((f) => ({ ...f, screen: f.vertices.map(project) })).sort((a, b) =>
    b.screen.reduce((s, p) => s + p.depth, 0) - a.screen.reduce((s, p) => s + p.depth, 0)), [facets, project]);
  const focused = focus.n != null || focus.product != null;
  const navigation = sliceNavigation(data, focus);
  const products = new Map(data.products.map((p) => [p.id, p]));
  const { x: X, z: Z, bottom: L, top: H } = BOUNDS;
  const nPosition = (n: number) => -X + (n - data.ns[0]) / (data.ns.at(-1)! - data.ns[0] || 1) * 2 * X;
  const productPosition = (i: number) => -Z + i / Math.max(1, data.products.length - 1) * 2 * Z;
  const yPosition = (v: number) => L + (v - scale.min) / (scale.max - scale.min) * (H - L);

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      const width = entry.contentRect.width, height = entry.contentRect.height;
      if (width && height) setSize({ width, height });
    });
    observer.observe(holder.current!);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    const element = holder.current!;
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      setCamera((c) => ({ ...c, zoom: Math.max(.5, Math.min(3.5, c.zoom * Math.exp(-e.deltaY * .0018))) }));
    };
    element.addEventListener('wheel', wheel, { passive: false });
    return () => element.removeEventListener('wheel', wheel);
  }, []);
  useEffect(() => {
    const changed = () => setFullscreen(document.fullscreenElement === stage.current);
    document.addEventListener('fullscreenchange', changed);
    return () => document.removeEventListener('fullscreenchange', changed);
  }, []);
  useEffect(() => { setHover(null); inspect.current(null); }, [metric, data]);

  const zoom = (amount: number) => setCamera((c) => ({ ...c, zoom: Math.max(.5, Math.min(3.5, c.zoom * amount)) }));
  const reset = () => { setCamera(INITIAL_CAMERA); setHover(null); onInspect(null); };
  const location = (event: PointerEvent<SVGSVGElement>) => {
    const rect = svg.current!.getBoundingClientRect();
    return { x: (event.clientX - rect.left) * size.width / rect.width, y: (event.clientY - rect.top) * size.height / rect.height };
  };
  const hit = (x: number, y: number) => {
    let found: typeof projected[number] | undefined, best = 100;
    // 从后向前绘制；同一位置优先命中靠近观察者的点。
    for (const p of projected) {
      const distance = (p.x - x) ** 2 + (p.y - y) ** 2;
      if (distance <= best) { best = distance; found = p; }
    }
    return found;
  };
  const pointerDown = (event: PointerEvent<SVGSVGElement>) => {
    if (event.button !== 0 && event.button !== 2) return;
    svg.current!.focus({ preventScroll: true });
    pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    gesture.current = { x: event.clientX, y: event.clientY, moved: pointers.current.size > 1, pan: event.button === 2 || event.shiftKey };
    event.currentTarget.setPointerCapture(event.pointerId);
    setHover(null); onInspect(null);
  };
  const pointerMove = (event: PointerEvent<SVGSVGElement>) => {
    const previous = pointers.current.get(event.pointerId);
    if (previous) {
      const before = [...pointers.current.values()];
      pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
      const after = [...pointers.current.values()];
      if (pointers.current.size > 1) {
        gesture.current.moved = true; setDragging(true);
        const distance = (a: typeof before) => Math.hypot(a[0].x - a[1].x, a[0].y - a[1].y);
        const ratio = distance(after) / (distance(before) || 1);
        setCamera((c) => ({ ...c, zoom: Math.max(.5, Math.min(3.5, c.zoom * ratio)),
          panX: c.panX + (event.clientX - previous.x) / 2, panY: c.panY + (event.clientY - previous.y) / 2 }));
      } else {
        if (Math.hypot(event.clientX - gesture.current.x, event.clientY - gesture.current.y) < 4 && !gesture.current.moved) return;
        gesture.current.moved = true; setDragging(true);
        const dx = event.clientX - previous.x, dy = event.clientY - previous.y;
        setCamera((c) => gesture.current.pan ? { ...c, panX: c.panX + dx, panY: c.panY + dy }
          : { ...c, yaw: c.yaw + dx * .007, pitch: Math.max(-1.2, Math.min(1.35, c.pitch + dy * .007)) });
      }
      return;
    }
    const { x, y } = location(event), point = hit(x, y);
    setHover(point ? { row: point.row, x: point.x, y: point.y } : null);
    onInspect(point?.row ?? null);
  };
  const pointerUp = (event: PointerEvent<SVGSVGElement>) => {
    const tracked = pointers.current.delete(event.pointerId);
    if (tracked && !gesture.current.moved && event.button === 0) {
      const { x, y } = location(event), point = hit(x, y);
      if (point) {
        onPick(point.row);
        onFocus(focusMode === 'n' ? { n: point.row.n, product: null } : { n: null, product: point.row.product });
      }
    }
    if (!pointers.current.size) setDragging(false);
  };
  const keyDown = (event: KeyboardEvent<SVGSVGElement>) => {
    if (event.target !== event.currentTarget) return;
    if (focused && !event.shiftKey && (event.key === 'ArrowLeft' || event.key === 'ArrowRight')) {
      event.preventDefault(); onStep(event.key === 'ArrowLeft' ? -1 : 1); return;
    }
    if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(event.key)) {
      event.preventDefault();
      const dx = event.key === 'ArrowLeft' ? -.12 : event.key === 'ArrowRight' ? .12 : 0;
      const dy = event.key === 'ArrowUp' ? -.1 : event.key === 'ArrowDown' ? .1 : 0;
      setCamera((c) => ({ ...c, yaw: c.yaw + dx, pitch: Math.max(-1.2, Math.min(1.35, c.pitch + dy)) }));
    } else if (event.key === '+' || event.key === '=') { event.preventDefault(); zoom(1.15); }
    else if (event.key === '-') { event.preventDefault(); zoom(1 / 1.15); }
    else if (event.key === '0') reset();
    else if (event.key === 'Escape') { onFocus({ n: null, product: null }); setHover(null); }
  };
  const line = (a: Vec3, b: Vec3, key: string, className = 'ps-grid-line', opacity?: number) => {
    const p = project(a), q = project(b);
    return <line key={key} className={className} x1={p.x} y1={p.y} x2={q.x} y2={q.y} opacity={opacity} />;
  };
  const label = (at: Vec3, content: string, className = 'ps-axis-label', anchor: 'start' | 'end' | 'middle' = 'middle') => {
    const p = project(at); return <text x={p.x} y={p.y} className={className} textAnchor={anchor}>{content}</text>;
  };
  const nTicks = data.ns.filter((_, i) => i % 4 === 0 || i === data.ns.length - 1 || data.ns[i] === focus.n);
  const hoverKey = hover ? `${hover.row.product}-${hover.row.n}` : '';
  const sequence = focus.product != null
    ? data.ns.map((n) => projected.find((p) => p.row.product === focus.product && p.row.n === n))
    : focus.n != null ? data.products.map((p) => projected.find((v) => v.row.product === p.id && v.row.n === focus.n)) : [];
  let slicePath = '', connected = false;
  for (const p of sequence) {
    if (!p) { connected = false; continue; }
    slicePath += `${connected ? 'L' : 'M'}${p.x},${p.y}`; connected = true;
  }
  const extremes = [...points].sort((a, b) => a.row[metric]! - b.row[metric]!);
  return <div ref={stage} className="ps-stage" style={{ '--metric-color': meta.color } as React.CSSProperties}>
    <div className="ps-chart-bar">
      <div className="ps-chart-title"><i /><span>{t(meta.cn, meta.en)}</span><small>{t('Y 轴', 'Y AXIS')}</small></div>
      <div className="ps-view-controls">
        <span className="ps-zoom-readout">{Math.round(camera.zoom * 100)}%</span>
        <button aria-label={t('缩小', 'Zoom out')} onClick={() => zoom(1 / 1.18)}>−</button>
        <button aria-label={t('放大', 'Zoom in')} onClick={() => zoom(1.18)}>+</button>
        <button onClick={reset}>{t('重置视角', 'Reset view')}</button>
        <button onClick={() => fullscreen ? document.exitFullscreen() : stage.current!.requestFullscreen()}>{fullscreen ? t('退出全屏', 'Exit fullscreen') : t('全屏', 'Fullscreen')}</button>
      </div>
    </div>
    {focused && <div className="ps-slice-toolbar">
      <div className="ps-slice-stepper"><button aria-label={t('上一个切片', 'Previous slice')} disabled={!navigation.previous} onClick={() => onStep(-1)}>←</button>
        <strong>{focus.product ? `${products.get(focus.product)?.code} · ${t(products.get(focus.product)?.name ?? '', focus.product)}` : `N = ${focus.n}`}</strong>
        <button aria-label={t('下一个切片', 'Next slice')} disabled={!navigation.next} onClick={() => onStep(1)}>→</button></div>
      <span className="ps-step-count">{navigation.index + 1} / {navigation.count} · {t('← → 切换', '← → to switch')}</span>
      <div className="ps-slice-actions"><button onClick={onAll}>{t('返回全部', 'Show all')}</button><button onClick={onOpenSlice}>{t('展开二维 ↗', 'Open in 2D ↗')}</button></div>
    </div>}
    <div ref={holder} className={`ps-viewport${dragging ? ' is-dragging' : ''}`}>
      <svg ref={svg} viewBox={`0 0 ${size.width} ${size.height}`} tabIndex={0} role="group"
        aria-label={t(`${meta.cn}三维图；横轴 N，纵轴指标，深度轴品种。聚焦时左右键切片；加减键缩放，0 重置。`, `${meta.en} in 3D. X: N; Y: metric; Z: product. Left/right switch focused slices; plus/minus zoom; 0 resets.`)}
        onPointerDown={pointerDown} onPointerMove={pointerMove} onPointerUp={pointerUp}
        onPointerCancel={(e) => { pointers.current.delete(e.pointerId); gesture.current.moved = true; setDragging(false); }}
        onPointerLeave={() => { if (!pointers.current.size) { setHover(null); onInspect(null); } }}
        onDoubleClick={reset} onContextMenu={(e) => e.preventDefault()} onKeyDown={keyDown}>
        <g className="ps-box">{BOX_EDGES.map(([a, b], i) => line(a, b, `box-${i}`, 'ps-box-line'))}</g>
        {data.ns.filter((_, i) => i % 2 === 0).map((n) => line([nPosition(n), L, -Z], [nPosition(n), L, Z], `n-${n}`))}
        {data.products.map((p, i) => line([-X, L, productPosition(i)], [X, L, productPosition(i)], `p-${p.id}`))}
        {scale.ticks.map((v, i) => <g key={`y-${i}`}>
          {line([-X, yPosition(v), Z], [X, yPosition(v), Z], `back-${i}`)}
          {label([-X - .16, yPosition(v), -Z], formatMetric(v, metric), 'ps-tick ps-value-tick', 'end')}
        </g>)}
        {line([-X, yPosition(0), -Z], [X, yPosition(0), -Z], 'zero', 'ps-zero-line')}
        <g className="ps-surface" opacity={focused ? .07 : .96} pointerEvents="none">{projectedFacets.map((f, i) =>
          <polygon key={i} points={f.screen.map((p) => `${p.x},${p.y}`).join(' ')} fill={surfaceColor(meta.color, f.value, scale.min, scale.max, f.light)} stroke={meta.color} strokeOpacity=".17" strokeWidth=".45" />)}</g>
        {focus.n != null && <polygon className="ps-focus-plane" points={[[nPosition(focus.n), L, -Z], [nPosition(focus.n), H, -Z], [nPosition(focus.n), H, Z], [nPosition(focus.n), L, Z]].map((p) => { const s = project(p as Vec3); return `${s.x},${s.y}`; }).join(' ')} />}
        {focus.product != null && <polygon className="ps-focus-plane" points={[[-X, L, productPosition(data.products.findIndex((p) => p.id === focus.product))], [-X, H, productPosition(data.products.findIndex((p) => p.id === focus.product))], [X, H, productPosition(data.products.findIndex((p) => p.id === focus.product))], [X, L, productPosition(data.products.findIndex((p) => p.id === focus.product))]].map((p) => { const s = project(p as Vec3); return `${s.x},${s.y}`; }).join(' ')} />}
        {focused && <g className="ps-slice-line" role="button" tabIndex={0} aria-label={t('展开截面到二维图', 'Open slice in 2D')}
          onPointerDown={(e) => e.stopPropagation()} onClick={onOpenSlice}
          onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onOpenSlice(); } }}>
          <path d={slicePath} fill="none" stroke={meta.color} strokeWidth="2.2" pointerEvents="none" />
          <path d={slicePath} fill="none" stroke="transparent" strokeWidth="13" pointerEvents="stroke" />
        </g>}
        {projected.map((p) => {
          const active = matchesFocus(p.row, focus), over = hoverKey === `${p.row.product}-${p.row.n}`;
          return <g key={`${p.row.product}-${p.row.n}`} className={`ps-data-point${active ? ' is-focused' : ' is-muted'}`} opacity={active || over ? 1 : .09} data-product={p.row.product} data-n={p.row.n}>
            {((focused && active) || over) && <circle cx={p.x} cy={p.y} r={over ? 9 : 6} fill={meta.color} opacity=".15" />}
            <circle className="ps-dot" cx={p.x} cy={p.y} r={over ? 4.8 : focused && active ? 3.6 : 1.5}
              fill={over ? '#fff5e8' : pointColor(meta.color, p.row[metric]!, scale.min, scale.max)} stroke={active ? meta.color : 'none'} strokeWidth=".4" />
          </g>;
        })}
        {nTicks.map((n) => {
          const p = project([nPosition(n), L, -Z - .22]);
          return <text key={n} x={p.x} y={p.y} className={`ps-tick ps-selectable${focus.n === n ? ' is-selected' : ''}`} textAnchor="middle" role="button" tabIndex={0}
            aria-label={`N = ${n}`} aria-pressed={focus.n === n}
            onPointerDown={(e) => e.stopPropagation()} onClick={() => onFocus({ product: null, n: focus.n === n ? null : n })}
            onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onFocus({ product: null, n: focus.n === n ? null : n }); } }}>{n}</text>;
        })}
        {data.products.map((product, i) => {
          const p = project([X + .16, L, productPosition(i)]);
          return <text key={product.id} x={p.x} y={p.y} dx="5" className={`ps-tick ps-selectable ps-product-tick${focus.product === product.id ? ' is-selected' : ''}`} textAnchor="start" role="button" tabIndex={0}
            aria-label={t(`聚焦${product.name}`, `Focus ${product.code}`)} aria-pressed={focus.product === product.id}
            onPointerDown={(e) => e.stopPropagation()} onClick={() => onFocus({ n: null, product: focus.product === product.id ? null : product.id })}
            onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onFocus({ n: null, product: focus.product === product.id ? null : product.id }); } }}>{product.code}</text>;
        })}
        {label([X + .2, L, -Z - .3], 'N', 'ps-axis-label', 'start')}
        {label([X + .32, L, Z + .2], t('品种', 'PRODUCT'), 'ps-axis-label', 'start')}
        {label([-X, H + .22, -Z], t(meta.cn, meta.en), 'ps-axis-label', 'end')}
        {!focused && extremes.length > 1 && [extremes[0], extremes.at(-1)!].map((p, i) => {
          const at = project(p.world);
          return <g key={i} className="ps-extreme" pointerEvents="none"><circle cx={at.x} cy={at.y} r="4" fill={meta.color} stroke="#f2e9dd" strokeWidth="1" />
            <text x={at.x + 10} y={at.y + (i ? -12 : 20)}>{i ? t('最高', 'HIGH') : t('最低', 'LOW')} {formatMetric(p.row[metric], metric)} · {products.get(p.row.product)!.code} / N{p.row.n}</text></g>;
        })}
      </svg>
      {hover && <div className="ps-point-tooltip" style={{ left: Math.max(8, Math.min(size.width - 185, hover.x + 16)), top: Math.max(8, Math.min(size.height - 86, hover.y - 78)) }}>
        <span>{products.get(hover.row.product)!.code} · N = {hover.row.n}</span>
        <strong>{formatMetric(hover.row[metric], metric)}</strong>
        <small>{t('点击聚焦', 'Click to focus')} {focusMode === 'n' ? 'N' : t('品种', 'product')}</small>
      </div>}
    </div>
    <div className="ps-chart-caption"><span><i />{focused ? t('点击高亮截面线，展开到二维图。', 'Click the highlighted slice to open it in 2D.') : t('曲面显示高低起伏；点击 N 或品种轴标签提取截面。', 'Explore the surface; click an N or product axis label to extract a slice.')}</span>
      <span>{t('近 → 远：品种均值由低到高', 'Near → far: ascending product mean')}</span>
      <span>{t('拖动旋转 · 右键或 Shift 拖动平移 · 滚轮缩放', 'Drag to rotate · Right/Shift-drag to pan · Scroll to zoom')}</span></div>
  </div>;
}
