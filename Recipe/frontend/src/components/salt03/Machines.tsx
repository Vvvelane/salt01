import type { ReactNode } from 'react';
import { NODES, PALETTE, ZONES, type NodeId, type Point, type Project } from './architecture';

type Colors = { top: string; side: string; front: string; stroke?: string };
type Shape = { project: Project; x: number; y: number; z: number; w: number; d: number };
type Outline = 'box' | 'chamfer' | 'hex' | 'round' | 'lens' | 'kite';
const coords = (points: Point[]) => points.map(([x, y]) => `${x},${y}`).join(' ');
const outlineFor: Record<Outline, Point[]> = {
  box: [[0, 0], [1, 0], [1, 1], [0, 1]],
  chamfer: [[.13, 0], [.87, 0], [1, .15], [1, .85], [.87, 1], [.13, 1], [0, .85], [0, .15]],
  hex: [[.15, 0], [.85, 0], [1, .5], [.85, 1], [.15, 1], [0, .5]],
  round: Array.from({ length: 24 }, (_, i) => [.5 + .5 * Math.cos(i * Math.PI / 12), .5 + .5 * Math.sin(i * Math.PI / 12)]),
  lens: [[.16, 0], [.82, 0], [1, .25], [1, .75], [.82, 1], [.16, 1], [0, .76], [0, .24]],
  kite: [[.21, 0], [.79, 0], [1, .21], [1, .78], [.78, 1], [.22, 1], [0, .78], [0, .21]],
};
const machineOutline: Record<NodeId, Outline> = {
  market: 'chamfer', es: 'hex', gap: 'lens', label: 'chamfer', drain: 'lens', feature: 'chamfer', cv: 'round',
  purge: 'hex', fit: 'lens', validation: 'kite', oos: 'kite', final: 'lens', holdout: 'chamfer',
};
const ground = (x: number, y: number, w: number, d: number, outline: Outline) =>
  outlineFor[outline].map(([u, v]): Point => [x + w * u, y + d * v]);
const quad = ({ project, x, y, z, w, d }: Shape) => [
  project(x, y, z), project(x + w, y, z), project(x + w, y + d, z), project(x, y + d, z),
];

function Volume({ project, points, z, h, top, side, front, stroke = '#34495850', opacity }: {
  project: Project; points: Point[]; z: number; h: number; opacity?: number;
} & Colors) {
  const upper = points.map(([x, y]) => project(x, y, z + h));
  const lower = points.map(([x, y]) => project(x, y, z));
  const dx = project(1, 0)[1], dy = project(0, 1)[1];
  const flat = Math.abs(upper[0][1] - lower[0][1]) < .0001;
  return <g stroke={stroke} strokeWidth=".8" strokeLinejoin="round" opacity={opacity}>
    {!flat && points.map(([x, y], i) => {
      const j = (i + 1) % points.length;
      const [nx, ny] = points[j];
      const normalX = ny - y, normalY = x - nx;
      if (normalX * dx + normalY * dy <= .0001) return null;
      return <polygon key={i} points={coords([upper[i], upper[j], lower[j], lower[i]])}
        fill={Math.abs(normalX) > Math.abs(normalY) ? front : side}/>;
    })}
    <polygon points={coords(upper)} fill={top}/>
  </g>;
}

function Block({ project, x, y, z = 0, w, d, h, outline = 'box', ...colors }: {
  project: Project; x: number; y: number; z?: number; w: number; d: number; h: number; opacity?: number; outline?: Outline;
} & Colors) {
  return <Volume project={project} points={ground(x, y, w, d, outline)} z={z} h={h} {...colors}/>;
}

function Surface({ project, x, y, z, w, d, fill, stroke = 'none' }: Shape & { fill: string; stroke?: string }) {
  return <polygon points={coords(quad({ project, x, y, z, w, d }))} fill={fill} stroke={stroke} strokeWidth=".7"/>;
}

function Trace({ project, points, color, width = 1.2 }: { project: Project; points: [number, number, number][]; color: string; width?: number }) {
  return <polyline points={coords(points.map(p => project(...p)))} stroke={color} strokeWidth={width} fill="none" strokeLinecap="round" strokeLinejoin="round"/>;
}

function Cylinder({ project, x, y, z, radius, height, ...colors }: {
  project: Project; x: number; y: number; z: number; radius: number; height: number;
} & Colors) {
  return <Volume project={project} points={ground(x - radius, y - radius, 2 * radius, 2 * radius, 'round')}
    z={z} h={height} stroke="#324a4b36" {...colors}/>;
}

export function Territory({ zone, project }: { zone: typeof ZONES[number]; project: Project }) {
  const { x, y, w, d } = zone;
  const palette = PALETTE[zone.tone];
  const label = project(x + 20, y + d - 6, 5);
  const u = project(1, 0);
  const angle = Math.atan2(u[1], u[0]) * 180 / Math.PI;
  const reverse = Math.abs(angle) > 90;
  const outline: Outline = zone.id === 'join' ? 'hex' : zone.id === 'excluded' ? 'lens' : 'chamfer';
  return <g className={`rx-zone rx-zone-${zone.id}`}>
    <polygon className="rx-deck-shadow" points={coords(ground(x - 3, y + 6, w + 5, d + 3, outline).map(([u, v]) => project(u, v, -4)))}/>
    <Block project={project} x={x} y={y} w={w} d={d} z={-8} h={11} top={palette.deck} side={palette.deckEdge} front={palette.deckEdge} stroke="#46606d38" outline={outline}/>
    <polygon points={coords(ground(x + 8, y + 8, w - 16, d - 16, outline).map(([u, v]) => project(u, v, 3.5)))} fill="none" stroke="#3e617436" strokeWidth=".7"/>
    <Surface project={project} x={x + w * .17} y={y + 11} z={4} w={w * .66} d={5} fill={palette.deckEdge}/>
    {[0, 1, 2, 3].map(i => <Surface key={i} project={project} x={x + w - 30 + i * 4} y={y + d - 16} z={4} w={2} d={7} fill={palette.line}/>)}
    {(zone.id === 'sample' || zone.id === 'validation') &&
      <text transform={`translate(${label.join(' ')}) rotate(${reverse ? angle - Math.sign(angle) * 180 : angle})`}
        textAnchor={reverse ? 'end' : 'start'} className="rx-deck-label">{zone.label}</text>}
  </g>;
}

const INSPECTION_TRACES: Partial<Record<NodeId, [number, number, number][]>> = {
  market: [[-30, 32, 11], [-11, 32, 11], [12, 32, 11]],
  es: [[-20, -15, 52], [21, -15, 52], [21, 7, 52], [-20, 7, 52]],
  gap: [[-30, 0, 17], [-13, 0, 17], [-10, 0, 49], [10, 0, 49], [13, 0, 17], [31, 0, 17]],
  label: [[-28, 9, 42], [-19, 5, 42], [-12, 8, 42], [-4, -2, 42], [5, 2, 42], [12, -8, 42], [24, -15, 42]],
  drain: [[-27, 0, 43], [0, 0, 43], [27, 0, 43]],
};

export function Machine({ id, project, bypass = false, opened = false, flowing = false }: {
  id: NodeId; project: Project; bypass?: boolean; opened?: boolean; flowing?: boolean;
}) {
  const { at: [x, y], size: [w, d], tone } = NODES[id];
  const p = PALETTE[tone];
  const outline = machineOutline[id];
  const at = (dx: number, dy: number, z = 0) => project(x + dx, y + dy, z);
  const byDepth = ([ax, ay]: number[], [bx, by]: number[]) => at(ax, ay)[1] - at(bx, by)[1];
  const block = (dx: number, dy: number, z: number, width: number, depth: number, height: number, colors: Colors, opacity?: number) =>
    <Block project={project} x={x + dx} y={y + dy} z={z} w={width} d={depth} h={height} {...colors} opacity={opacity}/>;
  const disc = (dx: number, dy: number, z: number, radius: number, height: number, colors: Colors) =>
    <Cylinder project={project} x={x + dx} y={y + dy} z={z} radius={radius} height={height} {...colors}/>;
  const surface = (dx: number, dy: number, z: number, width: number, depth: number, fill: string, stroke?: string) =>
    <Surface project={project} x={x + dx} y={y + dy} z={z} w={width} d={depth} fill={fill} stroke={stroke}/>;
  const trace = (line: [number, number, number][], color: string, width?: number) =>
    <Trace project={project} points={line.map(([dx, dy, z]) => [x + dx, y + dy, z])} color={color} width={width}/>;
  const dot = (dx: number, dy: number, z: number, fill: string, r = 2) => {
    const a = at(dx, dy, z);
    return <circle cx={a[0]} cy={a[1]} r={r} fill={fill}/>;
  };
  const cream = { top: '#f7fbf9', side: '#adc8c6', front: '#829e9c' };
  const navy = { top: p.dark, side: '#37546a', front: '#243949' };
  let body: ReactNode;

  switch (id) {
    case 'market':
      body = <>
        {[[-18, -16, 15, 45], [10, 16, 17, 59], [22, -21, 12, 35]].sort(byDepth).map(([dx, dy, r, h]) => <g key={dx}>
          {disc(dx, dy, 10, r + 2, 4, cream)}
          {disc(dx, dy, 13, r, h - 13, { top: p.top, side: '#409d89', front: '#276759' })}
          {disc(dx, dy, h - 16, r + .4, 3, { top: '#aee5da', side: '#d7fcf0', front: '#8bbab0' })}
          {disc(dx, dy, h - 10, r - .4, 10, { top: p.top, side: p.side, front: p.front })}
          {disc(dx, dy, h + .5, r * .55, 1.6, { top: '#327f6f', side: '#256556', front: '#256556' })}
          {dot(dx + 2, dy - 2, h + 2.5, p.light, 2)}
        </g>)}
        {surface(-34, 28, 10, 60, 7, '#203e40')}
        {Array.from({ length: 8 }, (_, i) => <g key={i}>{surface(-30 + i * 5, 29, 10.5, 2.4, 4, i % 3 === 0 ? '#b5f3a7' : '#52c9a6')}</g>)}
      </>;
      break;
    case 'es':
      body = <>
        {block(-36, -28, 10, 70, 50, 17, navy)}
        {block(-29, -24, 27, 57, 41, 10, { ...p, top: '#b6ddf2' })}
        {block(-26, -23, 37, 52, 37, 13, navy)}
        {surface(-23, -19, 50.3, 46, 30, '#6faecc', '#c5e5f0')}
        {Array.from({ length: 6 }, (_, i) => <g key={i}>
          {surface(-20 + i * 7, -15, 50.8, 3, 22, bypass ? '#9ab1bd' : '#244b65')}
          {surface(-19 + i * 7, -12, 51.1, 1, 16, bypass ? '#e8f3f4' : '#a9ecf5')}
        </g>)}
        {block(-30, 16, 13, 59, 11, 7, cream)}
        {trace([[-24, 23, 21], [-6, 23, 21], [6, 23, 21], [22, 23, 21]], bypass ? '#9be5c4' : '#2c8faf', 3)}
        {[-18, 0, 18].map(dx => <g key={dx}>{dot(dx, 17, 37, bypass ? '#d8eaed' : '#8df4ed', 2)}</g>)}
      </>;
      break;
    case 'gap':
      body = <>
        {block(-35, -27, 10, 69, 55, 5, cream)}
        {surface(-33, -11, 15.5, 67, 22, '#326b72')}
        {surface(-30, -7, 16, 62, 13, '#87dcd0')}
        {block(-10, -21, 15, 19, 6, 30, navy)}
        {block(-10, 15, 15, 19, 6, 30, navy)}
        <g className="rx-gate-head">
          {block(-11, -21, 39, 21, 42, 9, cream)}
          {block(-7, -14, 44, 13, 28, 8, { ...p, top: '#baeadd' })}
          {trace([[-4, -9, 52.5], [4, -9, 52.5], [4, 9, 52.5], [-4, 9, 52.5]], '#337671', 1.9)}
        </g>
        {trace([[-9, -9, 41], [-9, -9, 23]], '#a5f5db', 2)}
        {trace([[-9, 9, 41], [-9, 9, 29]], '#a5f5db', 2)}
        {block(20, 18, 15, 11, 8, 6, { top: '#fecc79', side: '#b37b46', front: '#98632b' })}
        {dot(23, 21, 22, '#fff6d6', 2)}
      </>;
      break;
    case 'label':
      body = <>
        {block(-39, -28, 10, 77, 54, 9, navy)}
        {block(-35, -25, 19, 69, 48, 20, { ...p, top: '#d4c7ee' })}
        {surface(-32, -21, 39.6, 63, 40, '#554785')}
        {[-15, 0, 14].map(dy => <g key={dy}>{trace([[-29, dy, 40.5], [28, dy, 40.5]], dy === 0 ? '#967fbd' : '#cdc0f4', dy === 0 ? .8 : 1.4)}</g>)}
        {trace([[-28, 9, 41.5], [-19, 5, 41.5], [-12, 8, 41.5], [-4, -2, 41.5], [5, 2, 41.5], [12, -8, 41.5], [24, -15, 41.5]], '#ffe3a4', 2.4)}
        {dot(24, -15, 42, '#fff3be', 2.6)}
        {block(-30, -27, 42, 60, 4, 6, { ...p, top: '#ebd9ff' })}
        {block(-30, 21, 42, 60, 4, 6, { ...p, top: '#ebd9ff' })}
        {[-18, -9, 0, 9, 18].map(dx => <g key={dx}>{surface(dx, 28, 10, 2.7, 4, p.light)}</g>)}
      </>;
      break;
    case 'drain':
      body = <>
        {block(-45, -24, 10, 90, 48, 4, { ...p, top: '#e7cba3' })}
        {[-27, 0, 27].map((dx, i) => [dx, 0, i]).sort(byDepth).map(([dx, , i]) => <g key={dx}>
          {disc(dx, 0, 14, 10.8, 26, { top: '#ffe0a9', side: '#d49a5f', front: '#ad744a' })}
          {disc(dx, 0, 23 + i * 2, 11.1, 2.3, cream)}
          {disc(dx, 0, 40, 7.5, 1.3, { top: '#bb7638', side: '#a6683d', front: '#995f32' })}
          {dot(dx, 0, 43, '#ffe3a7', 2)}
        </g>)}
      </>;
      break;
    case 'feature':
      body = <>
        {[0, 1, 2].map(i => <g key={i} className="rx-feature-layer" style={{ '--rx-layer-rise': `${-4 * i}px` } as React.CSSProperties}>
          {block(-32 + i * 4, -27 + i * 4, 12 + i * 13, 58, 51, 4, { ...cream, top: '#f0edf8', side: '#b8adc8', front: '#a294b4' }, .88)}
          {[0, 1, 2, 3, 4, 5].map(col => <g key={col}>{trace([[-26 + i * 4 + col * 7, -21 + i * 4, 17 + i * 13], [-26 + i * 4 + col * 7, 17 + i * 4, 17 + i * 13]], '#a69ec8', .7)}</g>)}
          {[0, 1, 2, 3, 4].map(row => <g key={row}>{trace([[-26 + i * 4, -21 + i * 4 + row * 8, 17 + i * 13], [18 + i * 4, -21 + i * 4 + row * 8, 17 + i * 13]], '#a69ec8', .7)}</g>)}
        </g>)}
        {dot(28, 22, 45, '#c3b2e6', 3)}
      </>;
      break;
    case 'cv':
      body = <>
        {block(-28, -28, 10, 56, 55, 12, cream)}
        {disc(0, 0, 22, 20, 13, { ...p, top: '#e0ecef' })}
        {disc(0, 0, 35, 14, 2, { top: '#cedde3', side: '#b7cbd3', front: '#95a8b5' })}
        {trace([[-11, 0, 38], [0, 0, 38], [0, -11, 38]], '#76939e', 2)}
        {trace([[0, 0, 38], [0, 10, 38], [9, 10, 38]], '#76939e', 2)}
        {[[-11, 0], [0, -11], [9, 10]].map(([dx, dy]) => <g key={dx}>{dot(dx, dy, 38, '#8ba8b5', 2)}</g>)}
      </>;
      break;
    case 'purge':
      body = <>
        {block(-28, -24, 10, 56, 48, 12, navy)}
        {block(-24, -21, 22, 48, 39, 20, cream)}
        {Array.from({ length: 7 }, (_, i) => <g key={i}>{block(-22 + i * 6.5, -19, 42, 2.5, 33, 5 + i % 2 * 3, { ...p, top: '#d8e7ed' })}</g>)}
      </>;
      break;
    case 'fit':
    case 'final':
      body = <>
        {[[-26, -25, 52], [2, -20, 42]].sort(byDepth).map(([dx, dy, h]) => <g key={dx}>
          {block(dx, dy, 10, 23, 39, h, navy)}
          {block(dx, dy, h + 9, 23, 39, 4, { ...p, top: '#d2e2e6' })}
          {[0, 1, 2, 3].map(i => <g key={i}>
            {trace([[dx - .4, dy + 5, 15 + i * 7], [dx - .4, dy + 33, 15 + i * 7]], '#89a6ab', 1.1)}
            {dot(dx - 1, dy + 30, 17 + i * 7, '#c1d1cb', 1.2)}
          </g>)}
        </g>)}
      </>;
      break;
    case 'validation':
    case 'oos':
      body = <>
        {block(-27, -23, 10, 54, 45, 7, cream)}
        {block(-23, -18, 17, 46, 35, 27, navy)}
        {surface(-20, -15, 44.6, 40, 28, '#c6dade', '#e4eff2')}
        {trace([[-17, 8, 45.4], [-9, 6, 45.4], [-4, 9, 45.4], [1, -3, 45.4], [7, 0, 45.4], [16, -9, 45.4]], '#73969d', 1.6)}
        {surface(-15, 11, 45.2, 31, 1, '#91b0b6')}
      </>;
      break;
    case 'holdout':
      body = <>
        {block(-33, -26, 10, 64, 48, 42, { top: '#354957', side: '#263e51', front: '#172d40' })}
        {block(-34, -22, 15, 2.5, 37, 30, { top: '#e2cc98', side: '#b48a53', front: '#a37849' })}
        {block(-36, -13, 23, 3.5, 19, 15, { top: '#f6d99d', side: '#d7ac63', front: '#d09d52' })}
        {trace([[-37, -9, 38], [-37, -9, 43], [-37, 3, 43], [-37, 3, 38]], '#dfb97f', 2.3)}
        {dot(-38, -3, 31, '#735c46', 2.1)}
        {surface(-24, -17, 52.6, 49, 29, '#798789', '#acaa91')}
        {trace([[-19, -12, 54], [18, -12, 54], [18, 8, 54], [-19, 8, 54], [-19, -12, 54]], '#d4ad6d')}
      </>;
      break;
  }
  const inspection = INSPECTION_TRACES[id];
  return <g className={opened ? 'rx-machine-assembly is-open' : 'rx-machine-assembly'} data-outline={outline}>
    <polygon points={coords(ground(x - w / 2 + 3, y - d / 2 + 6, w + 2, d + 2, outline).map(([u, v]) => project(u, v, 1)))} className="rx-machine-shadow"/>
    <Block project={project} x={x - w / 2} y={y - d / 2} z={3} w={w} d={d} h={7} top="#f4f7f6" side="#b5c3c7" front="#889fa5" outline={outline}/>
    <polygon points={coords(ground(x - w / 2 + 4, y - d / 2 + 4, w - 8, d - 8, outline).map(([u, v]) => project(u, v, 10.1)))}
      fill={opened ? p.deck : 'none'} stroke={opened ? p.line : p.deckEdge} strokeWidth={opened ? 1.4 : .7}/>
    <g className="rx-machine-core">
      {body}
      {opened && flowing && inspection && <polyline className="rx-module-scan" pathLength="100"
        points={coords(inspection.map(([u, v, z]) => at(u, v, z)))} stroke={p.light} strokeWidth="2.8" fill="none"/>}
    </g>
    {[-1, 1].map(side => <g key={side}>{dot((w / 2 - 5) * side, d / 2 - 5, 10.6, p.line, 1.3)}</g>)}
  </g>;
}
