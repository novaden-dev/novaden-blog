// Drawing helpers shared by the home page map and the map beside a note.

export type RGB = [number, number, number];
export type Point = [number, number];

export const clamp = (v: number, lo: number, hi: number) =>
  Math.max(lo, Math.min(hi, v));
export const mix = (a: number, b: number, t: number) => a + (b - a) * t;
export const css = (c: RGB, a = 1) =>
  `rgb(${c[0] | 0} ${c[1] | 0} ${c[2] | 0} / ${a})`;

/** Reads a #rrggbb custom property. */
export function readRGB(style: CSSStyleDeclaration, name: string): RGB {
  const hex = style.getPropertyValue(name).trim().replace("#", "");
  if (hex.length !== 6) return [128, 128, 128];
  return [0, 2, 4].map(i => parseInt(hex.slice(i, i + 2), 16)) as RGB;
}

type XY = { x: number; y: number };

/** A circuit-board trace: straight, one 45 degree corner, straight. */
export function trace(a: XY, b: XY): Point[] {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const d = Math.min(Math.abs(dx), Math.abs(dy));
  const sx = Math.sign(dx) * d;
  const sy = Math.sign(dy) * d;
  const flat = Math.abs(dx) > Math.abs(dy);
  const hx = flat ? (dx - sx) / 2 : 0;
  const hy = flat ? 0 : (dy - sy) / 2;
  return [
    [a.x, a.y],
    [a.x + hx, a.y + hy],
    [a.x + hx + sx, a.y + hy + sy],
    [b.x, b.y],
  ];
}

/** Strokes the part of a path between two fractions of its length. */
export function strokePath(
  ctx: CanvasRenderingContext2D,
  path: Point[],
  from: number,
  to: number
) {
  const lens = path
    .slice(1)
    .map((p, i) => Math.hypot(p[0] - path[i][0], p[1] - path[i][1]));
  const total = lens.reduce((sum, len) => sum + len, 0) || 1;
  let walked = 0;
  let open = false;
  ctx.beginPath();
  lens.forEach((len, i) => {
    const t0 = clamp((from * total - walked) / (len || 1), 0, 1);
    const t1 = clamp((to * total - walked) / (len || 1), 0, 1);
    walked += len;
    if (t1 <= t0) return;
    const at = (t: number): Point => [
      mix(path[i][0], path[i + 1][0], t),
      mix(path[i][1], path[i + 1][1], t),
    ];
    if (!open) ctx.moveTo(...at(t0));
    open = true;
    ctx.lineTo(...at(t1));
  });
  ctx.stroke();
}
