import { useEffect, useRef } from "react";

/**
 * Slow orange wave lines drifting across a black background, drawn on a canvas.
 * Sits behind the page and ignores clicks. Stays still for people who prefer less motion.
 */
export function Waves() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d")!;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0;
    let w = 0;
    let h = 0;

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio, 2);
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const LINES = 14;
    const draw = (t: number) => {
      ctx.clearRect(0, 0, w, h);
      for (let i = 0; i < LINES; i++) {
        const k = i / (LINES - 1);
        ctx.beginPath();
        for (let x = 0; x <= w; x += 8) {
          const u = x / w;
          const y = h * (0.55 + 0.25 * k)
            + Math.sin(u * 5 + t * 0.00025 + k * 2.2) * h * 0.06
            + Math.sin(u * 11 - t * 0.0004 + k * 4) * h * 0.02
            - u * h * 0.35;                      // rising to the right
          if (x === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.strokeStyle = `rgba(224, 122, 58, ${0.05 + 0.25 * (1 - Math.abs(k - 0.5) * 2)})`;
        ctx.lineWidth = 1;
        ctx.stroke();
      }
    };

    const loop = (t: number) => {
      draw(t);
      frame = requestAnimationFrame(loop);
    };

    resize();
    window.addEventListener("resize", resize);
    if (still) draw(0);
    else frame = requestAnimationFrame(loop);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", resize);
    };
  }, []);

  return <canvas ref={ref} className="waves" aria-hidden="true" />;
}
