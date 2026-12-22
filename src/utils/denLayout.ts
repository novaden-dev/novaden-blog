// Lays the posts out as an archipelago on a square grid: one island per
// collection, one cell per post. It runs at build time and is deterministic,
// so the same corpus always produces the same map.

export type DenNode = {
  island: string;
  /** Posts sharing a section are pulled together inside their island. */
  section: string;
  /** Indexes of the posts this one links to. */
  out: number[];
};

type Cell = { x: number; y: number };

const GAP = 3.2; // empty cells kept between islands, room for a label

/** Stable pseudo-random value in 0..1 for a cell. */
const noise = (x: number, y: number, seed: number) => {
  const n = Math.sin(x * 127.1 + y * 311.7 + seed * 74.7) * 43758.5453;
  return n - Math.floor(n);
};

export function layoutDen(nodes: DenNode[]): Cell[] {
  const near = nodes.map(() => new Set<number>());
  nodes.forEach((node, i) =>
    node.out.forEach(j => {
      near[i].add(j);
      near[j].add(i);
    })
  );

  const members = new Map<string, number[]>();
  nodes.forEach((node, i) =>
    members.set(node.island, [...(members.get(node.island) ?? []), i])
  );
  const islands = [...members.entries()]
    .sort((a, b) => b[1].length - a[1].length)
    .map(([, ids], i) => ({
      ids,
      r: Math.sqrt(ids.length / Math.PI) * 1.2 + 0.6,
      x: Math.cos(i * 2.4) * (4 + i * 3) * 1.6,
      y: Math.sin(i * 2.4) * (4 + i * 3),
    }));

  // Settle the islands: pulled to the middle (harder vertically, because
  // screens are wide), pushed apart where they would touch.
  for (let step = 0; step < 600; step++) {
    for (const island of islands) {
      island.x *= 0.995;
      island.y *= 0.982;
    }
    for (let a = 0; a < islands.length; a++) {
      for (let b = a + 1; b < islands.length; b++) {
        const p = islands[a];
        const q = islands[b];
        const dx = q.x - p.x || 0.01;
        const dy = q.y - p.y || 0.01;
        const dist = Math.hypot(dx, dy);
        const overlap = p.r + q.r + GAP - dist;
        if (overlap <= 0) continue;
        const share = q.r / (p.r + q.r);
        p.x -= (dx / dist) * overlap * share;
        p.y -= (dy / dist) * overlap * share;
        q.x += (dx / dist) * overlap * (1 - share);
        q.y += (dy / dist) * overlap * (1 - share);
      }
    }
  }

  const cells: Cell[] = nodes.map(() => ({ x: 0, y: 0 }));
  const taken = new Set<string>();
  const key = (x: number, y: number) => `${x},${y}`;

  islands.forEach((island, seed) => {
    const cx = Math.round(island.x);
    const cy = Math.round(island.y);
    const frontier = new Map<string, Cell>([[key(cx, cy), { x: cx, y: cy }]]);
    const placed: number[] = [];

    // The most connected post is the middle of its island; the rest grow
    // outwards, each taking the free edge cell closest to what it relates to.
    const order = [...island.ids].sort((a, b) => near[b].size - near[a].size);
    for (const id of order) {
      const kin = placed.filter(
        other =>
          near[id].has(other) || nodes[other].section === nodes[id].section
      );
      let best: Cell | undefined;
      let bestScore = Infinity;
      for (const cell of frontier.values()) {
        if (taken.has(key(cell.x, cell.y))) continue;
        const pull = kin.length
          ? kin.reduce(
              (sum, k) =>
                sum + Math.hypot(cells[k].x - cell.x, cells[k].y - cell.y),
              0
            ) / kin.length
          : 0;
        const score =
          Math.hypot(cell.x - cx, cell.y - cy) +
          pull * 0.7 +
          noise(cell.x, cell.y, seed) * 2.2;
        if (score < bestScore) {
          bestScore = score;
          best = cell;
        }
      }
      if (!best) continue;
      cells[id] = best;
      placed.push(id);
      taken.add(key(best.x, best.y));
      frontier.delete(key(best.x, best.y));
      for (const [ox, oy] of [
        [1, 0],
        [-1, 0],
        [0, 1],
        [0, -1],
      ]) {
        const next = { x: best.x + ox, y: best.y + oy };
        if (!taken.has(key(next.x, next.y)))
          frontier.set(key(next.x, next.y), next);
      }
    }
  });

  const minX = Math.min(...cells.map(cell => cell.x));
  const minY = Math.min(...cells.map(cell => cell.y));
  return cells.map(cell => ({ x: cell.x - minX, y: cell.y - minY }));
}
