import { useEffect, useRef, useState, type PointerEvent } from 'react';
import type { Hit, NodeId, Point } from './architecture';

const SAME = (a?: Hit, b?: Hit) => a?.kind === b?.kind && a?.id === b?.id;

function canvasHit(target: Element): Hit | undefined {
  const module = target.closest<SVGElement>('[data-module-control], [data-node]');
  const node = module?.dataset.moduleControl ?? module?.dataset.node;
  if (node) return { kind: 'node', id: node as NodeId };
  const edge = target.closest<SVGElement>('[data-edge]')?.dataset.edge;
  return edge ? { kind: 'edge', id: edge } : undefined;
}

function towardPanel(origin: Point, point: Point, panel: DOMRect) {
  const [x, y] = point;
  // Desktop has the sidebar on the left. The narrow layout puts it above the canvas.
  const horizontal = origin[0] > panel.right + 6;
  const from = horizontal ? origin[0] : origin[1];
  const to = horizontal ? panel.right : panel.bottom;
  const at = horizontal ? x : y;
  const spread = horizontal ? y : x;
  const start = horizontal ? origin[1] : origin[0];
  const low = horizontal ? panel.top : panel.left;
  const high = horizontal ? panel.bottom : panel.right;
  if (from <= to || at >= from - 3 || at < to - 16) return false;
  const share = Math.min(1, (from - at) / (from - to));
  return spread >= start + (low - start) * share - 16 && spread <= start + (high - start) * share + 16;
}

export function useSceneInspector() {
  const [active, setActive] = useState<Hit>();
  const panel = useRef<HTMLElement>(null);
  const current = useRef<Hit | undefined>(undefined);
  const origin = useRef<Point | undefined>(undefined);
  const timeout = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const waiting = useRef<number | undefined>(undefined);
  const keyboard = useRef(false);

  const cancel = () => { clearTimeout(timeout.current); timeout.current = undefined; waiting.current = undefined; };
  useEffect(() => () => clearTimeout(timeout.current), []);

  function show(hit: Hit | undefined) {
    if (SAME(current.current, hit)) return;
    current.current = hit;
    setActive(hit);
  }

  function clear() {
    cancel();
    origin.current = undefined;
    keyboard.current = false;
    show(undefined);
  }

  function defer(delay: number) {
    if (waiting.current === delay) return;
    cancel();
    waiting.current = delay;
    timeout.current = setTimeout(clear, delay);
  }

  function track(event: PointerEvent<HTMLElement>) {
    if (event.pointerType === 'touch' || !(event.target instanceof Element)) return;
    const point: Point = [event.clientX, event.clientY];
    keyboard.current = false;
    if (panel.current?.contains(event.target)) {
      origin.current = undefined;
      cancel();
      return;
    }
    const next = canvasHit(event.target);
    const bounds = panel.current?.getBoundingClientRect();
    const approaching = current.current && origin.current && bounds && towardPanel(origin.current, point, bounds);
    if (next) {
      cancel();
      if (approaching && !SAME(current.current, next)) {
        // A straight path to the sidebar can cross a pipe or another module.
        // Switch to that object if the pointer stops there for a moment.
        timeout.current = setTimeout(() => {
          origin.current = point;
          show(next);
        }, 170);
        return;
      }
      origin.current = point;
      show(next);
    } else if (current.current) {
      // Give the pointer time to cross empty canvas to the controls it is approaching.
      defer(approaching ? 720 : 135);
    }
  }

  function open(hit: Hit, focusControls = false) {
    cancel();
    keyboard.current = focusControls;
    show(hit);
    if (focusControls) requestAnimationFrame(() => {
      const element = panel.current?.querySelector('select') ?? panel.current?.querySelector('button');
      element?.focus();
    });
  }

  function leave(event: PointerEvent<HTMLElement>) {
    if (event.pointerType !== 'touch' && !keyboard.current) clear();
  }

  return { active, panel, track, open, leave, clear };
}
