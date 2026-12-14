import { useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { useLanguage } from '../../i18n';
import type { ProjectionPoint } from '../../salt03';

export type Dimension = '2D' | '3D';
export type Layers = { positive: boolean; negative: boolean; unlabelled: boolean };
export type Counts = { candidates: number; baseline: number; selected: number; label: number; intersection: number };
type XY = [number, number];
type XYZ = [number, number, number];
type Bounds = [XY, XY, XY];
type Anchor = { coordinates: XYZ; flags: number };
export type Camera = { x: number; y: number; zoom: number; yaw: number; pitch: number };
type Rect = { start: XY; end: XY };
type Brush = Partial<Record<Dimension, Rect>>;

const ES0 = 1, ES = 2, UP = 4, DOWN = 8;
const LABEL = UP | DOWN;
const DEFAULT_CAMERA: Camera = { x: 0, y: 0, zoom: 1, yaw: -.63, pitch: .48 };
export const INITIAL_VIEWS = { '2D': DEFAULT_CAMERA, '3D': DEFAULT_CAMERA };
const axes = ['mu_20', 'sigma_20', 'atr_20'];
const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value));
export function isVisible({ flags }: Anchor, layers: Layers) {
  if (!(flags & ES)) return false;
  if (flags & UP) return layers.positive;
  if (flags & DOWN) return layers.negative;
  return layers.unlabelled;
}

export function anchorPoints(points: ProjectionPoint[], dimension: Dimension): Anchor[] {
  const result: Anchor[] = [];
  for (const [x, y, z, flags] of points) {
    if (x !== null && y !== null && (dimension === '2D' || z !== null)) {
      result.push({ coordinates: [x, y, z ?? 0], flags });
    }
  }
  return result;
}

export function countFlags(items: number[]): Counts {
  const counts: Counts = { candidates: items.length, baseline: 0, selected: 0, label: 0, intersection: 0 };
  for (const flags of items) {
    if (flags & ES0) counts.baseline++;
    if (flags & ES) counts.selected++;
    if (flags & LABEL) counts.label++;
    if ((flags & ES) && (flags & LABEL)) counts.intersection++;
  }
  return counts;
}

function getBounds(points: Anchor[]): Bounds {
  const bounds: Bounds = [[Infinity, -Infinity], [Infinity, -Infinity], [Infinity, -Infinity]];
  for (const { coordinates } of points) coordinates.forEach((value, axis) => {
    const range = bounds[axis];
    range[0] = Math.min(range[0], value);
    range[1] = Math.max(range[1], value);
  });
  return bounds.map(([min, max], axis) => {
    if (!Number.isFinite(min)) return axis === 0 ? [-.01, .01] : [0, .05];
    const pad = Math.max((max - min) * .045, .00001);
    return [axis === 0 ? min - pad : Math.max(0, min - pad), max + pad];
  }) as Bounds;
}

function transform(bounds: Bounds, width: number, height: number, mode: Dimension, camera: Camera) {
  const left = 67, right = 27, top = 25, bottom = 54;
  const w = Math.max(width - left - right, 1), h = Math.max(height - top - bottom, 1);
  const center: XY = [left + w / 2 + camera.x * w, top + h / 2 + camera.y * h];
  const [cy, sy] = [Math.cos(camera.yaw), Math.sin(camera.yaw)];
  const [cp, sp] = [Math.cos(camera.pitch), Math.sin(camera.pitch)];
  const fit = Math.min(w, h) * .77 * camera.zoom;
  const [xSpan, ySpan, zSpan] = bounds.map(([low, high]) => high - low);
  const project = ([a, b, c]: XYZ): XY => {
    const x = (a - bounds[0][0]) / xSpan - .5;
    const y = (b - bounds[1][0]) / ySpan - .5;
    const z = (c - bounds[2][0]) / zSpan - .5;
    if (mode === '2D') return [center[0] + x * w * camera.zoom, center[1] - y * h * camera.zoom];
    const depth = x * sy + y * cy;
    return [center[0] + (x * cy - y * sy) * fit, center[1] + (depth * sp - z * cp) * fit];
  };
  return { left, top, w, h, project };
}

type Frame = ReturnType<typeof transform>;

function line(context: CanvasRenderingContext2D, from: XY, to: XY) {
  context.beginPath();
  context.moveTo(...from);
  context.lineTo(...to);
  context.stroke();
}

function drawAxes(context: CanvasRenderingContext2D, frame: Frame, bounds: Bounds, mode: Dimension, width: number, height: number) {
  const { left, top, w, h, project } = frame;
  const low: XYZ = [bounds[0][0], bounds[1][0], bounds[2][0]];
  const high: XYZ = [bounds[0][1], bounds[1][1], bounds[2][1]];
  context.lineWidth = 1;
  context.font = '10px ui-monospace, SFMono-Regular, monospace';
  const percent = (value: number) => `${(value * 100).toFixed(2)}%`;
  if (mode === '2D') {
    const [xmin, ymax] = project(low), [xmax, ymin] = project(high);
    for (let axis = 0; axis < 2; axis++) {
      const screenMin = axis === 0 ? xmin : ymax;
      const screenMax = axis === 0 ? xmax : ymin;
      const start = axis === 0 ? left : top + h;
      const end = axis === 0 ? left + w : top;
      const span = screenMax - screenMin;
      const [lo, hi] = bounds[axis];
      const steps = axis === 0 && w < 440 ? 4 : 6;
      for (let n = 0; n <= steps; n++) {
        const fraction = n / steps;
        const position = start + (end - start) * fraction;
        const data = lo + (hi - lo) * ((position - screenMin) / span);
        context.strokeStyle = '#dee9e6';
        context.fillStyle = '#536e70';
        if (axis === 0) {
          line(context, [position, top], [position, top + h]);
          context.textAlign = 'center';
          context.fillText(percent(data), position, top + h + 17);
        } else {
          line(context, [left, position], [left + w, position]);
          context.textAlign = 'right';
          context.fillText(percent(data), left - 8, position + 3);
        }
      }
    }
    context.strokeStyle = '#92aaa7';
    line(context, [left, top], [left, top + h]);
    line(context, [left, top + h], [left + w, top + h]);
    context.fillStyle = '#254d51';
    context.font = 'bold 12px ui-monospace, SFMono-Regular, monospace';
    context.textAlign = 'center';
    context.fillText(axes[0], left + w / 2, height - 12);
    context.save();
    context.translate(15, top + h / 2);
    context.rotate(-Math.PI / 2);
    context.fillText(axes[1], 0, 0);
    context.restore();
    return;
  }
  for (let i = 0; i <= 5; i++) {
    const x = low[0] + (high[0] - low[0]) * i / 5;
    const y = low[1] + (high[1] - low[1]) * i / 5;
    context.strokeStyle = '#d6e4e0';
    line(context, project([x, low[1], low[2]]), project([x, high[1], low[2]]));
    line(context, project([low[0], y, low[2]]), project([high[0], y, low[2]]));
  }
  context.strokeStyle = '#8ea8a6';
  const origin = project(low);
  axes.forEach((name, axis) => {
    const at = [...low] as XYZ;
    at[axis] = high[axis];
    const end = project(at);
    line(context, origin, end);
    const offsetX = end[0] >= origin[0] ? 7 : -7;
    const offsetY = end[1] >= origin[1] ? 14 : -7;
    context.textAlign = end[0] < origin[0] ? 'right' : 'left';
    context.fillStyle = '#254d51';
    context.fillText(name, clamp(end[0] + offsetX, 62, width - 62), clamp(end[1] + offsetY, 14, height - 12));
    context.fillStyle = '#536e70';
    context.textAlign = 'center';
    for (let i = 1; i <= 3; i++) {
      at[axis] = low[axis] + (high[axis] - low[axis]) * i / 4;
      const [x, y] = project(at);
      line(context, [x - 2, y - 2], [x + 2, y + 2]);
      context.fillText(percent(at[axis]), x + (axis === 2 ? -25 : 0), y + (axis === 2 ? 4 : 13));
    }
  });
}

function drawPoints(context: CanvasRenderingContext2D, points: Anchor[], coordinates: XY[], layers: Layers, baseline: boolean, region?: Rect) {
  const { clientWidth, clientHeight } = context.canvas;
  for (let index = 0; index < points.length; index++) {
    if (!isVisible(points[index], layers)) continue;
    const { flags } = points[index];
    const [x, y] = coordinates[index];
    if (x < 0 || y < 0 || x > clientWidth || y > clientHeight) continue;
    context.globalAlpha = region && !inside([x, y], region) ? .17 : .78;
    context.fillStyle = flags & UP ? '#087a52' : flags & DOWN ? '#c23042' : baseline ? '#151c21' : '#534487';
    context.beginPath();
    context.arc(x, y, flags & LABEL ? 1.4 : 1.15, 0, 2 * Math.PI);
    context.fill();
  }
  context.globalAlpha = 1;
}

const inside = ([x, y]: XY, { start, end }: Rect) =>
  x >= Math.min(start[0], end[0]) && x <= Math.max(start[0], end[0]) &&
  y >= Math.min(start[1], end[1]) && y <= Math.max(start[1], end[1]);

export function ProjectionPlot({ points, mode, layers, baseline, camera, onCamera, onRegion }: {
  points: Anchor[]; mode: Dimension; layers: Layers; baseline: boolean; camera: Camera;
  onCamera: (camera: Camera) => void; onRegion: (counts?: Counts) => void;
}) {
  const { t } = useLanguage();
  const canvas = useRef<HTMLCanvasElement>(null);
  const [size, setSize] = useState({ width: 1, height: 1, dpr: 1 });
  const [tool, setTool] = useState<'view' | 'brush'>('view');
  const [brush, setBrush] = useState<Brush>({});
  const drag = useRef<{ at: XY; camera: Camera; picking: boolean; panning: boolean }>(undefined);
  const [transient, setTransient] = useState<Rect>();
  const region = transient ?? brush[mode];
  const { width, height, dpr } = size;
  const bounds = useMemo(() => getBounds(points), [points]);
  const frame = useMemo(() => transform(bounds, width, height, mode, camera), [bounds, width, height, mode, camera]);
  const xy = useMemo(() => points.map(item => frame.project(item.coordinates)), [points, frame]);
  const localRect = region && { start: [region.start[0] * width, region.start[1] * height] as XY,
    end: [region.end[0] * width, region.end[1] * height] as XY };

  useLayoutEffect(() => {
    const el = canvas.current!;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setSize({ width, height, dpr: Math.min(window.devicePixelRatio || 1, 2) });
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const element = canvas.current!;
    const ctx = element.getContext('2d');
    if (!ctx || width < 2 || height < 2) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    drawAxes(ctx, frame, bounds, mode, width, height);
    ctx.save();
    if (mode === '2D') { ctx.beginPath(); ctx.rect(frame.left, frame.top, frame.w, frame.h); ctx.clip(); }
    drawPoints(ctx, points, xy, layers, baseline, localRect);
    ctx.restore();
    if (localRect) {
      const { start, end } = localRect;
      const dx = end[0] - start[0], dy = end[1] - start[1];
      ctx.fillStyle = '#2a89901e';
      ctx.fillRect(...start, dx, dy);
      ctx.strokeStyle = '#2a7880';
      ctx.setLineDash([5, 3]);
      ctx.strokeRect(...start, dx, dy);
      ctx.setLineDash([]);
    }
  }, [points, xy, frame, bounds, width, height, dpr, mode, layers, baseline, region]);

  useEffect(() => {
    if (transient) return;
    const saved = brush[mode];
    if (!saved) { onRegion(); return; }
    const selected = points.filter((point, index) => {
      if (!isVisible(point, layers)) return false;
      const [x, y] = xy[index];
      if (mode === '2D' && (x < frame.left || x > frame.left + frame.w || y < frame.top || y > frame.top + frame.h)) return false;
      return inside([x / width, y / height], saved);
    });
    onRegion(countFlags(selected.map(item => item.flags)));
  }, [xy, points, width, height, frame, mode, layers, brush, transient, onRegion]);

  const zoom = (factor: number) => onCamera({ ...camera, zoom: clamp(camera.zoom * factor, .45, 16) });
  const wheel = useRef(zoom);
  wheel.current = zoom;
  useEffect(() => {
    const element = canvas.current!;
    const handle = (event: WheelEvent) => {
      event.preventDefault();
      wheel.current(Math.exp(clamp(-event.deltaY, -170, 170) * .002));
    };
    element.addEventListener('wheel', handle, { passive: false });
    return () => element.removeEventListener('wheel', handle);
  }, []);

  const pointerAt = (event: PointerEvent<HTMLCanvasElement>): XY => {
    const box = event.currentTarget.getBoundingClientRect();
    return [(event.clientX - box.left) / width, (event.clientY - box.top) / height];
  };
  function grip(event: PointerEvent<HTMLCanvasElement>) {
    if (event.button !== 0) return;
    const at = pointerAt(event);
    const picking = tool === 'brush' || event.shiftKey;
    drag.current = { at, camera, picking, panning: mode === '2D' || event.altKey };
    event.currentTarget.focus({ preventScroll: true });
    event.currentTarget.setPointerCapture(event.pointerId);
    if (picking) setTransient({ start: at, end: at });
  }
  function move(event: PointerEvent<HTMLCanvasElement>) {
    const active = drag.current;
    if (!active) return;
    const at = pointerAt(event);
    const dx = at[0] - active.at[0], dy = at[1] - active.at[1];
    if (active.picking) setTransient({ start: active.at, end: at });
    else if (active.panning) onCamera({ ...active.camera, x: active.camera.x + dx, y: active.camera.y + dy });
    else onCamera({ ...active.camera, yaw: active.camera.yaw + dx * 5.5, pitch: clamp(active.camera.pitch + dy * 4, -1.4, 1.4) });
  }
  function release(event: PointerEvent<HTMLCanvasElement>) {
    const active = drag.current;
    if (active?.picking && event.type === 'pointerup') {
      const end = pointerAt(event);
      const [x, y] = active.at;
      const area = Math.abs(end[0] - x) * width >= 4 && Math.abs(end[1] - y) * height >= 4;
      setBrush(old => ({ ...old, [mode]: area ? { start: active.at, end } : undefined }));
    }
    drag.current = undefined;
    setTransient(undefined);
  }
  function key(event: KeyboardEvent<HTMLCanvasElement>) {
    const delta: Record<string, XY> = { ArrowLeft: [-.06, 0], ArrowRight: [.06, 0], ArrowUp: [0, -.06], ArrowDown: [0, .06] };
    if (event.key in delta) {
      event.preventDefault();
      const [dx, dy] = delta[event.key];
      if (mode === '3D' && !event.altKey) onCamera({ ...camera, yaw: camera.yaw + dx * 4, pitch: clamp(camera.pitch + dy * 4, -1.4, 1.4) });
      else onCamera({ ...camera, x: camera.x + dx, y: camera.y + dy });
    } else if (['+', '=', '-'].includes(event.key)) {
      event.preventDefault();
      zoom(event.key === '-' ? 1 / 1.2 : 1.2);
    } else if (event.key === '0') onCamera(DEFAULT_CAMERA);
  }

  return <div className="projection-plot">
    <canvas ref={canvas} width={Math.max(1, Math.round(width * dpr))} height={Math.max(1, Math.round(height * dpr))}
      aria-label={mode === '2D' ? t('二维市场状态散点图', '2D market state scatter plot') : t('三维市场状态散点图', '3D market state scatter plot')}
      className={tool === 'brush' ? 'is-brushing' : ''} tabIndex={0}
      onPointerDown={grip} onPointerMove={move} onPointerUp={release} onPointerCancel={release} onKeyDown={key}/>
    <div className="projection-plot-tools" role="group" aria-label={t('视角和框选', 'Camera and selection')}>
      <button type="button" aria-label={t('缩小', 'Zoom out')} onClick={() => zoom(1 / 1.2)}>−</button>
      <button type="button" aria-label={t('放大', 'Zoom in')} onClick={() => zoom(1.2)}>+</button>
      <button type="button" onClick={() => onCamera(DEFAULT_CAMERA)}>{t('复位', 'Reset')}</button>
      <button type="button" aria-pressed={tool === 'brush'} onClick={() => setTool(value => value === 'view' ? 'brush' : 'view')}>{t('框选', 'Brush')}</button>
      {brush[mode] && <button type="button" onClick={() => setBrush(old => ({ ...old, [mode]: undefined }))}>{t('清除', 'Clear')}</button>}
    </div>
  </div>;
}
