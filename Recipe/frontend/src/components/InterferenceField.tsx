import { useEffect, useRef } from 'react';

// The paired, phase-shifted sequence informs the surface, never the research data.
const SEED = 'e4b5c6d7e8f90a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b';
const PAIRS = SEED.match(/../g)!.map((pair) => parseInt(pair, 16) / 255);

/** A decorative optical surface, rendered locally without textures or WebGL. */
export function InterferenceField({ active = true }: { active?: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const currentPhase = useRef(0.65);
  useEffect(() => {
    const element = canvas.current;
    const context = element?.getContext('2d');
    if (!element || !context) return;
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
    let frame = 0, previous = 0, phase = currentPhase.current, width = 0, height = 0, visible = true;

    const draw = () => {
      context.clearRect(0, 0, width, height);
      if (!width || !height) return;
      const scale = Math.min(width * 0.43, height * 0.83);
      const tilt = 0.54 + Math.sin(phase * 0.25) * 0.09;
      const gradient = context.createLinearGradient(width * 0.1, height * 0.2, width * 0.9, height * 0.8);
      gradient.addColorStop(0, '#80b8dd');
      gradient.addColorStop(0.42, '#d7e8f9');
      gradient.addColorStop(0.64, '#e4b5c6');
      gradient.addColorStop(1, '#e8a16e');
      context.strokeStyle = gradient;
      context.lineWidth = 0.75;
      for (let ring = 0; ring < 48; ring++) {
        const v = ring / 48 * Math.PI * 2;
        const offset = PAIRS[ring % PAIRS.length] * 0.04;
        context.beginPath();
        for (let segment = 0; segment <= 144; segment++) {
          const u = segment / 144 * Math.PI * 2;
          const twist = v + u * 2 + phase;
          const radius = 0.73 + Math.cos(twist) * (0.19 + offset);
          const x = Math.cos(u) * radius;
          const y = Math.sin(twist) * 0.24;
          const z = Math.sin(u) * radius;
          const py = y * Math.cos(tilt) + z * Math.sin(tilt);
          const px = x * Math.cos(-0.16) - py * Math.sin(-0.16);
          const sy = x * Math.sin(-0.16) + py * Math.cos(-0.16);
          const screenX = width / 2 + px * scale;
          const screenY = height * 0.54 + sy * scale;
          if (!segment) context.moveTo(screenX, screenY);
          else context.lineTo(screenX, screenY);
        }
        context.globalAlpha = 0.13 + (Math.sin(v + phase) + 1) * 0.15;
        context.stroke();
      }
      context.globalAlpha = 1;
    };
    const animate = (time: number) => {
      if (time - previous >= 40) {
        phase += Math.min((time - previous) / 1000, 0.08) * 0.13;
        previous = time;
        draw();
      }
      frame = requestAnimationFrame(animate);
    };
    const sync = () => {
      cancelAnimationFrame(frame);
      draw();
      if (active && visible && !document.hidden && !reduced.matches) {
        previous = performance.now();
        frame = requestAnimationFrame(animate);
      }
    };
    const resize = new ResizeObserver(([entry]) => {
      width = entry.contentRect.width;
      height = entry.contentRect.height;
      const ratio = Math.min(window.devicePixelRatio || 1, 1.5);
      element.width = Math.round(width * ratio);
      element.height = Math.round(height * ratio);
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      sync();
    });
    const intersection = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; sync(); });
    resize.observe(element);
    intersection.observe(element);
    document.addEventListener('visibilitychange', sync);
    reduced.addEventListener('change', sync);
    return () => {
      currentPhase.current = phase;
      cancelAnimationFrame(frame);
      resize.disconnect();
      intersection.disconnect();
      document.removeEventListener('visibilitychange', sync);
      reduced.removeEventListener('change', sync);
    };
  }, [active]);
  return <canvas ref={canvas} className="interference-field" aria-hidden="true" />;
}
