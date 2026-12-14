import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react';
import { useLanguage } from '../../i18n';
import type { Salt03Summary } from '../../salt03';
import { buildEdges, DEFAULT_ORIENTATION, NODES, PALETTE, projection, sceneBounds, smoothWire, ZONES, type Hit, type NodeId, type Orientation, type Point, type Project, type Projection } from './architecture';
import { Machine, Territory } from './Machines';
import { useSceneInspector } from './useSceneInspector';

export type SceneDetails = {
  title: string;
  text: string;
  metrics?: [label: string, value: string][];
};

type Camera = { factor: number; x: number; y: number };
const CENTER: Camera = { factor: 1, x: 0, y: 0 };
const LIVE_NODES: NodeId[] = ['market', 'es', 'gap', 'label', 'drain'];
const ADJUSTABLE: NodeId[] = ['market', 'es', 'gap', 'label'];
const number = (value: number) => value.toLocaleString('en-US');
const clamp = (value: number, min: number, max: number) => Math.min(Math.max(value, min), Math.max(min, max));

type Edge = ReturnType<typeof buildEdges>[number];

function Pipe({ edge, project, ratio, isSelected, subdued, paused, label, activate, focus }: {
  edge: Edge; project: Project; ratio: number; isSelected: boolean; subdued: boolean; paused: boolean;
  label: string; activate: (focusControls?: boolean) => void; focus: () => void;
}) {
  const points = edge.way.map(([x, y]) => project(x, y, 10));
  const path = smoothWire(points);
  const active = edge.count != null && edge.count > 0;
  const thickness = active ? 3 + 7.8 * Math.sqrt(ratio) : 2;
  const length = points.slice(1).reduce((total, p, index) => total + Math.hypot(p[0] - points[index][0], p[1] - points[index][1]), 0);
  const duration = Math.max(1, length / (isSelected ? 83 : 60));
  const palette = PALETTE[edge.tone];
  const particles = Math.max(2, Math.round(length / 34));
  const classes = `rx-pipe ${active ? 'is-live' : 'is-idle'} ${isSelected ? 'is-selected' : ''} ${subdued ? 'is-subdued' : ''}`;
  return <g className={classes} data-scene-hit data-edge={edge.id} tabIndex={0} role="button" aria-label={label}
    onFocus={focus} onClick={event => { event.stopPropagation(); activate(); }}
    onKeyDown={event => {
      if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); event.stopPropagation(); activate(true); }
    }}>
    {active ? <>
      <path d={path} stroke={palette.dark} strokeWidth={thickness + 7} opacity=".18" transform="translate(1.5 4)"/>
      <path d={path} stroke={palette.dark} strokeWidth={thickness + 4.3}/>
      <path d={path} stroke={palette.light} strokeWidth={thickness + 2.2} opacity=".63"/>
      <path d={path} stroke={`url(#rx-flow-${edge.tone})`} strokeWidth={thickness}/>
      <path d={path} stroke={palette.light} opacity=".37" strokeWidth={Math.max(1, thickness * .16)} transform="translate(0 -1.1)"/>
      <path d={path} className="rx-fluid-band" pathLength="100" stroke={palette.light} strokeWidth={thickness * .59} style={{ animationDuration: `${duration}s` }}/>
      {!paused && Array.from({ length: particles }, (_, index) => <g key={index} className="rx-particle">
        <ellipse rx={Math.max(2.6, thickness * .42)} ry={Math.max(1.1, thickness * .16)} fill="#effff8" opacity={.63 + .26 * (index % 2)}>
          <animateMotion path={path} dur={`${duration}s`} begin={`${-index * duration / particles}s`} repeatCount="indefinite" rotate="auto"/>
        </ellipse>
      </g>)}
    </> : <path className="rx-pipe-idle" d={path} stroke={palette.line} strokeDasharray="4 6" strokeWidth={isSelected ? 3.2 : 2.2}/>}
    {points.filter((_, index) => index === 0 || index === points.length - 1).map(([x, y], index) => <g key={index}>
      <circle cx={x} cy={y} r={thickness * .53 + 2.7} fill={active ? palette.dark : '#f0f4f5'} stroke={palette.line} strokeWidth="1"/>
      <circle cx={x} cy={y} r={Math.max(1.25, thickness * .34)} fill={active ? palette.light : palette.deckEdge}/>
    </g>)}
    <path d={path} className="rx-pipe-hit" stroke="transparent" strokeWidth="22"/>
  </g>;
}

function stageCount(node: NodeId, summary?: Salt03Summary) {
  if (!summary) return null;
  const { counts } = summary;
  switch (node) {
    case 'market': case 'es': case 'gap': case 'label': return number(counts[node]);
    case 'drain': return number(counts.market - counts.label);
    default: return null;
  }
}

function ToolIcon({ name }: { name: 'fit' | 'minus' | 'plus' | 'pause' | 'play' | 'orbit' }) {
  const paths = {
    fit: 'M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5',
    minus: 'M5 12h14', plus: 'M5 12h14m-7-7v14', pause: 'M9 5v14m6-14v14', play: 'm8 4 12 8-12 8Z',
    orbit: 'M3 12a9 5.2 0 1 0 15-3.8M3 12l-1.5-3m1.5 3 3-1.5M12 3c3 2.6 4.1 5.6 4.1 9S15 18.4 12 21',
  };
  return <svg viewBox="0 0 24 24" aria-hidden="true"><path d={paths[name]} fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"/></svg>;
}

export function Salt03Canvas({ summary, sampling, describe, controls, heading, overview, onProjection }: {
  summary?: Salt03Summary; sampling?: string; describe: (hit: Hit) => SceneDetails;
  controls: (node: NodeId) => ReactNode; heading: ReactNode; overview: ReactNode; onProjection?: () => void;
}) {
  const { t } = useLanguage();
  const svg = useRef<SVGSVGElement>(null);
  const [size, setSize] = useState({ w: 1120, h: 690 });
  const [mode, setMode] = useState<Projection>('iso');
  const [camera, setCamera] = useState<Camera>(CENTER);
  const [orientation, setOrientation] = useState<Orientation>(DEFAULT_ORIENTATION);
  const [orbit, setOrbit] = useState(false);
  const [dragging, setDragging] = useState(false);
  const inspector = useSceneInspector();
  const [paused, setPaused] = useState(() => typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches);
  const pointer = useRef<{ id: number; at: Point; camera: Camera; orientation: Orientation; orbit: boolean; moved: boolean } | undefined>(undefined);
  const project = useMemo(() => projection(mode, orientation), [mode, orientation]);
  const bounds = useMemo(() => sceneBounds(project), [project]);
  const edges = useMemo(() => buildEdges(summary), [summary]);
  const order = useMemo(() => (Object.keys(NODES) as NodeId[]).sort((a, b) => project(...NODES[a].at)[1] - project(...NODES[b].at)[1]), [project]);
  const frameTop = 34;
  const frameHeight = size.h - frameTop - 59;
  const fitted = Math.min((size.w - 26) / bounds.w, Math.max(frameHeight, 200) / bounds.h);
  // Leave enough detail for touch exploration. Fit is always one tap away.
  const mobileScale = .72;
  const scale = fitted * camera.factor;
  const tx = (size.w - bounds.w * scale) / 2 - bounds.x * scale + camera.x;
  const ty = frameTop + (frameHeight - bounds.h * scale) / 2 - bounds.y * scale + camera.y;
  const hit = dragging ? undefined : inspector.active;
  const chosen = hit ? describe(hit) : undefined;
  const moduleControls = hit?.kind === 'node' && ADJUSTABLE.includes(hit.id) ? controls(hit.id) : undefined;
  const edgeHit = hit?.kind === 'edge' ? edges.find(edge => edge.id === hit.id) : undefined;
  const highlighted = new Set<NodeId>();
  if (hit?.kind === 'node') {
    highlighted.add(hit.id);
    edges.forEach(edge => {
      if (edge.from === hit.id) highlighted.add(edge.to);
      if (edge.to === hit.id) highlighted.add(edge.from);
    });
  }
  if (edgeHit) { highlighted.add(edgeHit.from); highlighted.add(edgeHit.to); }

  useEffect(() => {
    const element = svg.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      const w = entry.contentRect.width, h = entry.contentRect.height;
      if (w && h) setSize({ w, h });
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  function zoom(multiplier: number, anchor: Point = [size.w / 2, frameTop + frameHeight / 2]) {
    const centerX = size.w / 2, centerY = frameTop + frameHeight / 2;
    setCamera(old => {
      const factor = clamp(old.factor * multiplier, .55, 4.8);
      const ratio = factor / old.factor;
      return { factor, x: (old.x - anchor[0] + centerX) * ratio + anchor[0] - centerX,
        y: (old.y - anchor[1] + centerY) * ratio + anchor[1] - centerY };
    });
  }
  const wheel = useRef(zoom);
  wheel.current = zoom;
  useEffect(() => {
    const element = svg.current;
    if (!element) return;
    const handle = (event: WheelEvent) => {
      event.preventDefault();
      const box = element.getBoundingClientRect();
      wheel.current(Math.exp(-clamp(event.deltaY, -160, 160) * .0024), [event.clientX - box.left, event.clientY - box.top]);
    };
    element.addEventListener('wheel', handle, { passive: false });
    return () => element.removeEventListener('wheel', handle);
  }, []);

  function grip(event: PointerEvent<SVGSVGElement>) {
    const rotate = mode === 'iso' && (event.button === 2 || event.altKey || orbit);
    if (event.button !== 0 && !rotate) return;
    if (event.button === 0 && !event.altKey && (event.target as Element).closest('[data-scene-hit]')) return;
    if (event.button !== 0) event.preventDefault();
    pointer.current = { id: event.pointerId, at: [event.clientX, event.clientY], camera, orientation, orbit: rotate, moved: false };
    event.currentTarget.setPointerCapture(event.pointerId);
    inspector.clear();
  }
  function pan(event: PointerEvent<SVGSVGElement>) {
    const current = pointer.current;
    if (!current || current.id !== event.pointerId) return;
    const dx = event.clientX - current.at[0], dy = event.clientY - current.at[1];
    if (!current.moved && Math.hypot(dx, dy) < 3) return;
    current.moved = true;
    setDragging(true);
    if (current.orbit) {
      setOrientation({ azimuth: ((current.orientation.azimuth - dx * .45) % 360 + 360) % 360,
        elevation: clamp(current.orientation.elevation + dy * .23, 16, 72) });
    } else setCamera({ ...current.camera, x: current.camera.x + dx, y: current.camera.y + dy });
  }
  function release(event: PointerEvent<SVGSVGElement>) {
    if (pointer.current?.id !== event.pointerId) return;
    if (!pointer.current.moved && event.type !== 'pointercancel' && event.button === 0) inspector.clear();
    pointer.current = undefined;
    setDragging(false);
  }
  function key(event: KeyboardEvent<SVGSVGElement>) {
    if (event.target !== event.currentTarget) return;
    const movement: Record<string, Point> = { ArrowLeft: [38, 0], ArrowRight: [-38, 0], ArrowUp: [0, 38], ArrowDown: [0, -38] };
    if (event.key in movement) {
      event.preventDefault();
      const [dx, dy] = movement[event.key];
      setCamera(old => ({ ...old, x: old.x + dx, y: old.y + dy }));
    } else if (event.key === '0') { setCamera(CENTER); setOrientation(DEFAULT_ORIENTATION); }
    else if (event.key === '+' || event.key === '=') zoom(1.2);
    else if (event.key === '-') zoom(1 / 1.2);
    else if (mode === 'iso' && (event.key === '[' || event.key === ']')) {
      const increment = event.key === '[' ? -12 : 12;
      setOrientation(old => ({ ...old, azimuth: (old.azimuth + increment + 360) % 360 }));
    }
  }
  const activateNode = (id: NodeId, focusControls = false) => inspector.open({ kind: 'node', id }, focusControls);
  const inspectOnMobile = () => {
    const [x, y] = project(...NODES.label.at);
    const factor = Math.min(4.8, mobileScale / fitted);
    const nextScale = fitted * factor;
    setCamera({ factor, x: (bounds.x + bounds.w / 2 - x) * nextScale, y: (bounds.y + bounds.h / 2 - y) * nextScale });
  };

  return <div className="rx-layout" onPointerMove={event => { if (!pointer.current) inspector.track(event); }}
    onPointerLeave={inspector.leave} onKeyDown={event => { if (event.key === 'Escape') inspector.clear(); }}
    onBlur={event => { if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) inspector.clear(); }}>
    <aside className="rx-rail">
      {heading}
      {chosen ? <section className="rx-inspect" role="region" aria-label={chosen.title} ref={inspector.panel}>
        <div className="rx-inspect-head"><span/><strong>{chosen.title}</strong>
          <button type="button" aria-label={t('关闭详情', 'Close details')} onClick={inspector.clear}>×</button>
        </div>
        <p>{chosen.text}</p>
        {chosen.metrics && <dl>{chosen.metrics.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>}
        {moduleControls && <div className="rx-module-controls">{moduleControls}</div>}
      </section> : overview}
    </aside>
    <div className={`rx-system${mode === 'plan' ? ' is-plan' : ''}${mode === 'iso' && orbit ? ' is-orbit' : ''}${dragging ? ' is-dragging' : ''}${paused ? ' is-paused' : ''}`}>
    <svg ref={svg} className="rx-stage" tabIndex={0} role="group" aria-label={t('SALT03 研究系统画布', 'SALT03 research system canvas')}
      onPointerDown={grip} onPointerMove={pan} onPointerUp={release} onPointerCancel={release} onKeyDown={key}
      onContextMenu={event => { if (mode === 'iso') event.preventDefault(); }}>
      <defs>
        {(Object.keys(PALETTE) as (keyof typeof PALETTE)[]).map(tone => <linearGradient key={tone} id={`rx-flow-${tone}`} x1="0" y1="-150" x2="1800" y2="850" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor={PALETTE[tone].line}/><stop offset=".58" stopColor={PALETTE[tone].side}/><stop offset="1" stopColor={PALETTE[tone].light}/>
        </linearGradient>)}
      </defs>
      <g transform={`translate(${tx} ${ty}) scale(${scale})`} data-camera={`${camera.factor.toFixed(3)},${camera.x.toFixed(1)},${camera.y.toFixed(1)}`}
        data-orientation={`${orientation.azimuth.toFixed(1)},${orientation.elevation.toFixed(1)}`}>
        {[...ZONES].sort((a, b) => project(a.x + a.w / 2, a.y + a.d / 2)[1] - project(b.x + b.w / 2, b.y + b.d / 2)[1])
          .map(zone => <Territory key={zone.id} zone={zone} project={project}/>)}
        {edges.map(edge => {
          const isSelected = edgeHit?.id === edge.id || (hit?.kind === 'node' && (edge.to === hit.id || edge.from === hit.id));
          const from = NODES[edge.from], to = NODES[edge.to];
          return <Pipe key={edge.id} edge={edge} project={project} ratio={(edge.count ?? 0) / Math.max(summary?.counts.market ?? 0, 1)}
            isSelected={isSelected} subdued={Boolean(hit && !isSelected)} paused={paused} label={`${t(from.zh, from.name)} → ${t(to.zh, to.name)}`}
            activate={focus => inspector.open({ kind: 'edge', id: edge.id }, focus)}
            focus={() => inspector.open({ kind: 'edge', id: edge.id })}/>;
        })}
        {order.map(id => {
          const node = NODES[id];
          const [x, y] = project(...node.at);
          const flat = mode === 'plan';
          const [uX, uY] = project(1, 0), [vX, vY] = project(0, 1);
          const width = (node.size[0] * Math.abs(uX) + node.size[1] * Math.abs(vX)) / 2;
          const front = (node.size[0] * Math.abs(uY) + node.size[1] * Math.abs(vY)) / 2;
          const count = stageCount(id, summary);
          const active = !hit || highlighted.has(id);
          const selected = hit?.kind === 'node' && hit.id === id;
          const locked = id === 'holdout';
          const ready = Boolean(summary) && LIVE_NODES.includes(id);
          const nodeText = t(node.zh, node.name);
          const flag = LIVE_NODES.includes(id) ? count ?? '—' : locked ? t('已冻结', 'Locked') : t('未运行', 'Not run');
          const align = flat ? (id === 'es' || id === 'gap' || id === 'label' ? 25 : 0) : id === 'purge' ? -37 : id === 'final' ? 39 : 0;
          const opensProjection = id === 'label' && !!onProjection;
          const activate = (keyboard = false) => { if (opensProjection) onProjection?.(); else activateNode(id, keyboard); };
          return <g key={id} data-scene-hit data-node={id} tabIndex={0} role="button"
            aria-label={`${nodeText}${flag ? ` · ${flag}` : ''}`} aria-pressed={opensProjection ? undefined : selected} aria-haspopup={opensProjection ? 'dialog' : undefined}
            className={`rx-machine ${ready ? 'is-ready' : 'is-idle'} ${locked ? 'is-locked' : ''} ${selected ? 'is-selected' : ''} ${active ? '' : 'is-subdued'}`}
            onFocus={() => activateNode(id)} onClick={event => { event.stopPropagation(); activate(); }}
            onKeyDown={event => {
              if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); event.stopPropagation(); activate(true); }
            }}>
            <rect className="rx-machine-hit" x={x - width - 11} y={y - front - (flat ? 9 : node.height + 9)} width={2 * width + 22} height={2 * front + (flat ? 0 : node.height) + 42} rx="11"/>
            <Machine id={id} project={project} opened={selected} flowing={ready && !paused}
              bypass={id === 'es' && (sampling ?? summary?.configuration.es) === 'ES0_DailyAll'}/>
            <g transform={`translate(${x + align} ${y + front + 10})`} className="rx-machine-label">
              <text textAnchor="middle">{id === 'purge' ? 'Purge' : nodeText}</text>
              <text textAnchor="middle" dy="16" className="rx-machine-value" style={{ fill: ready ? PALETTE[node.tone].dark : undefined }}>{flag}</text>
            </g>
          </g>;
        })}
        {ADJUSTABLE.map(id => {
          const node = NODES[id];
          const [x, y] = project(...node.at, node.height * .75);
          const active = hit?.kind === 'node' && hit.id === id;
          return <g key={id} data-scene-hit data-module-control={id} tabIndex={0} role="button" aria-expanded={active}
            aria-label={t(`${node.zh}设置`, `${node.name} settings`)} className="rx-module-switch" transform={`translate(${x + 27} ${y - 4})`}
            onFocus={() => activateNode(id)} onClick={event => { event.stopPropagation(); activateNode(id); }} onKeyDown={event => {
              if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); event.stopPropagation(); activateNode(id, true); }
            }}>
            <circle r="11"/><path d="M-5 -3h10m-10 6h10M-2 -6v6m4 0v6"/>
          </g>;
        })}
      </g>
    </svg>
    {size.w < 650 && mobileScale > scale * 1.1 && <button type="button" className="rx-mobile-zoom" onClick={inspectOnMobile}>{t('放大查看', 'Zoom to inspect')}</button>}
    <div className="rx-scene-legend"><span><i/>{t('样本流', 'Samples')}</span><span><i/>{t('排除', 'Excluded')}</span><span><i/>{t('未运行', 'Not run')}</span></div>
    <div className="rx-camera-tools" role="group" aria-label={t('画布控制', 'Canvas controls')}>
      <button type="button" title={t('全图', 'Fit to view')} aria-label={t('全图', 'Fit to view')} onClick={() => { setCamera(CENTER); inspector.clear(); }}><ToolIcon name="fit"/></button>
      <button type="button" title={t('缩小', 'Zoom out')} aria-label={t('缩小', 'Zoom out')} onClick={() => zoom(1 / 1.22)}><ToolIcon name="minus"/></button>
      <button type="button" title={t('放大', 'Zoom in')} aria-label={t('放大', 'Zoom in')} onClick={() => zoom(1.22)}><ToolIcon name="plus"/></button>
      {mode === 'iso' && <button type="button" title={t('旋转视角 · 拖动画布', 'Orbit · drag the canvas')} aria-label={t('旋转视角', 'Orbit camera')}
        aria-pressed={orbit} onClick={() => setOrbit(value => !value)}><ToolIcon name="orbit"/></button>}
      <button type="button" title={paused ? t('播放流动', 'Play flow') : t('暂停流动', 'Pause flow')} aria-label={t('暂停或播放流动', 'Pause or play flow')} aria-pressed={paused} onClick={() => setPaused(value => !value)}><ToolIcon name={paused ? 'play' : 'pause'}/></button>
      <button type="button" title={mode === 'iso' ? t('俯视', 'Top view') : t('等轴测', 'Isometric view')} aria-label={t('切换等轴测与俯视', 'Switch isometric and top view')} aria-pressed={mode === 'plan'} onClick={() => { setMode(value => value === 'iso' ? 'plan' : 'iso'); setCamera(CENTER); inspector.clear(); }}><b>{mode === 'iso' ? '2D' : 'ISO'}</b></button>
    </div>
    </div>
  </div>;
}
