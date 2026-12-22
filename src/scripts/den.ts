// The stage on the home page. Squares are measured off the real listing, drawn on a
// canvas while they travel, and handed back to the listing when they land.

import { navigate } from "astro:transitions/client";
import {
  clamp,
  css,
  mix,
  readRGB,
  strokePath,
  trace,
  type Point,
  type RGB,
} from "./den-draw";
import { pickRandom, readSlugs, slugOf } from "./den-memory";

type Post = {
  t: string;
  d: string;
  h: string;
  k: string;
  g: string;
  m: number;
  p: string;
  q: string;
  o: number[];
  x: number;
  y: number;
};
type View = "list" | "map" | "time";
type Pose = { x: number; y: number; s: number; a: number; c: RGB };
type Tile = Pose & {
  from: Pose;
  to: Pose;
  start: number;
  span: number;
  bend: number;
  /** Eased 0..1 emphasis from the pointer, and a decaying flash. */
  lift: number;
  ping: number;
  dim: number;
};

const mixRGB = (a: RGB, b: RGB, t: number): RGB => [
  mix(a[0], b[0], t),
  mix(a[1], b[1], t),
  mix(a[2], b[2], t),
];
/** Slow lift, fast flight, a small overshoot on landing. */
const flight = (t: number) => {
  const e = t < 0.5 ? 8 * t ** 4 : 1 - (-2 * t + 2) ** 4 / 2;
  return e + Math.sin(t * Math.PI) * 0.045 * t;
};

let teardown: (() => void) | undefined;

function initDen() {
  teardown?.();
  teardown = undefined;

  const root = document.querySelector<HTMLElement>("[data-den]");
  const raw = document.getElementById("den-data")?.textContent;
  if (!root || !raw) return;

  const $ = <T extends HTMLElement>(name: string) =>
    root.querySelector<T>(`[data-den-${name}]`)!;
  const stage = $<HTMLElement>("stage");
  const canvas = $<HTMLCanvasElement>("canvas");
  const head = $<HTMLElement>("head");
  const read = $<HTMLElement>("read");
  const filter = $<HTMLInputElement>("filter");
  const count = $<HTMLElement>("count");
  const ctx = canvas.getContext("2d")!;
  const html = document.documentElement;
  const gone = new AbortController();
  const signal = gone.signal;
  const still = matchMedia("(prefers-reduced-motion: reduce)");

  const coarse = matchMedia("(pointer: coarse)");

  const posts: Post[] = JSON.parse(raw);
  // Matched by address, since pinned posts sit out of order, and captured once:
  // sorting moves the elements, not these references.
  const byHref = new Map(
    [...root.querySelectorAll<HTMLElement>(".file")].map(row => [
      row.getAttribute("href"),
      row,
    ])
  );
  const rows = posts.map(post => byHref.get(post.h));
  const dots = rows.map(row =>
    row?.querySelector<HTMLElement>(".file-dot, .file-star")
  );

  const inbound = posts.map((): number[] => []);
  posts.forEach((post, i) => post.o.forEach(j => inbound[j].push(i)));
  const near = posts.map((post, i) => new Set([...post.o, ...inbound[i]]));
  const edges = posts.flatMap((post, i) => post.o.map(j => [i, j] as Point));

  let done = readSlugs();
  const isRead = (i: number) => done.has(slugOf(posts[i].h));
  const FRESH = 14 * 24 * 60 * 60 * 1000;
  const fresh = posts.map(post => Date.now() - Date.parse(post.p) < FRESH);
  /** A random pick hops across the map before it lands. */
  let spin: { hops: number[]; next: number; at: number } | null = null;

  let isReadNow = posts.map((_, i) => isRead(i));

  let view: View = "list";
  let W = 0;
  let H = 0;
  let cell = 20;
  let frame = 0;
  let last = 0;
  let settleAt = 0;
  let active = -1;
  let activeAt = 0;
  let pointer: Point | null = null;
  let matches: Set<number> | null = null;
  let opening: { i: number; at: number } | null = null;
  let waves: { x: number; y: number; at: number }[] = [];
  let packets: {
    path: Point[];
    at: number;
    span: number;
    a: number;
    b: number;
  }[] = [];
  let nextPacket = 0;
  let labels: {
    text: string;
    x: number;
    y: number;
    c: RGB;
    align: CanvasTextAlign;
  }[] = [];
  let ground: Point[] = [];

  /* ---------- colours ---------- */

  let ink: RGB = [0, 0, 0];
  let paper: RGB = [0, 0, 0];
  let accent: RGB = [0, 0, 0];
  let soft: RGB = [0, 0, 0];
  let font = "monospace";
  let islandRGB = new Map<string, RGB>();
  let kindRGB = new Map<string, RGB>();

  function readColours() {
    const style = getComputedStyle(root!);
    const get = (name: string) => readRGB(style, name);
    soft = get("--soft");
    ink = get("--foreground");
    paper = get("--background");
    accent = get("--accent");
    font = style.getPropertyValue("--font-mono") || "monospace";
    islandRGB = new Map(
      posts.map(post => [post.g, get(`--i-${post.g.replace(/\s+/g, "-")}`)])
    );
    kindRGB = new Map([
      ["notes", get("--k-notes")],
      ["journal", get("--k-journal")],
      ["cert-review", get("--k-cert")],
    ]);
  }
  readColours();

  /* ---------- where every square goes ---------- */

  const blank: Pose = { x: 0, y: 0, s: 7, a: 0, c: soft };
  const tiles: Tile[] = posts.map((_, i) => ({
    ...blank,
    from: blank,
    to: blank,
    start: 0,
    span: 1,
    bend: ((i * 37) % 100) / 100 - 0.5,
    lift: 0,
    ping: 0,
    dim: 0,
  }));

  function fit() {
    const box = head.getBoundingClientRect();
    const bar = document.querySelector(".statusbar");
    const pinned = bar && getComputedStyle(bar).position === "fixed";
    const bottom =
      innerHeight - (pinned ? bar.getBoundingClientRect().height : 0);
    root!.style.setProperty("--den-head-h", `${box.height}px`);
    W = box.width;
    H = bottom - box.bottom;
    Object.assign(stage.style, {
      left: `${box.left}px`,
      top: `${box.bottom}px`,
      width: `${W}px`,
      height: `${H}px`,
    });
    const dpr = Math.min(devicePixelRatio || 1, 2);
    canvas.width = Math.round(W * dpr);
    canvas.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function listPoses(): Pose[] {
    const box = stage.getBoundingClientRect();
    return posts.map((post, i) => {
      const r = dots[i]?.getBoundingClientRect();
      const c = kindRGB.get(post.k) ?? soft;
      if (!r || !r.width) return { x: W / 2, y: H + 60, s: 7, a: 0, c };
      // Rows far off screen wait just past the edge, so they stream in.
      return {
        x: r.left - box.left + r.width / 2,
        y: clamp(
          r.top - box.top + r.height / 2,
          -40 - (i % 9) * 14,
          H + 40 + (i % 9) * 14
        ),
        s: r.width,
        a: 1,
        c,
      };
    });
  }

  function mapPoses(): Pose[] {
    const room = H - 96;
    const tall = W < room;
    const cx = posts.map(p => (tall ? p.y : p.x));
    const cy = posts.map(p => (tall ? p.x : p.y));
    const cols = Math.max(...cx) + 1;
    const lines = Math.max(...cy) + 1;
    cell = Math.min((W - 48) / cols, (room - 64) / lines, 34);
    const ox = (W - cols * cell) / 2 + cell / 2;
    const oy = (room - lines * cell) / 2 + cell / 2 + 10;
    const most = Math.max(...inbound.map(list => list.length), 1);

    ground = [];
    for (let x = ox % cell; x < W; x += cell)
      for (let y = oy % cell; y < room; y += cell) ground.push([x, y]);

    const poses = posts.map((post, i) => ({
      x: ox + cx[i] * cell,
      y: oy + cy[i] * cell,
      s: cell * mix(0.42, 0.9, Math.sqrt(inbound[i].length / most)),
      a: 1,
      c: islandRGB.get(post.g) ?? soft,
    }));

    labels = [...islandRGB].map(([name, c]) => {
      const mine = poses.filter((_, i) => posts[i].g === name);
      const x = mine.reduce((sum, p) => sum + p.x, 0) / mine.length;
      const half = (name.length + 4) * 3.4;
      return {
        text: `${name} ${mine.length}`,
        x: clamp(x, half + 8, W - half - 8),
        y: Math.min(...mine.map(p => p.y)) - cell / 2 - 9,
        c,
        align: "center" as const,
      };
    });
    return poses;
  }

  function timePoses(): Pose[] {
    const room = H - 96;
    const months = new Map<string, number[]>();
    posts.forEach((post, i) => {
      const month = post.p.slice(0, 7);
      months.set(month, [...(months.get(month) ?? []), i]);
    });
    const keys = [...months.keys()].sort();
    const tallest = Math.max(...[...months.values()].map(ids => ids.length));
    // Pick the column width that gives the biggest squares in this space.
    let wide = 1;
    cell = 0;
    for (let w = 1; w <= 8; w++) {
      const size = Math.min(
        (W - 48) / (keys.length * (w + 1) - 1),
        (room - 90) / Math.ceil(tallest / w),
        30
      );
      if (size > cell) [cell, wide] = [size, w];
    }
    const groups = [...islandRGB.keys()];
    const ox = (W - (keys.length * (wide + 1) - 1) * cell) / 2;
    const floor = room - 48;
    const poses: Pose[] = posts.map(() => blank);
    labels = [];
    ground = [];

    keys.forEach((month, col) => {
      const ids = months.get(month)!;
      ids.sort(
        (a, b) =>
          groups.indexOf(posts[a].g) - groups.indexOf(posts[b].g) ||
          posts[a].p.localeCompare(posts[b].p)
      );
      const left = ox + col * (wide + 1) * cell;
      ids.forEach((id, n) => {
        poses[id] = {
          x: left + ((n % wide) + 0.5) * cell,
          y: floor - (Math.floor(n / wide) + 0.5) * cell,
          s: cell * 0.8,
          a: 1,
          c: islandRGB.get(posts[id].g) ?? soft,
        };
      });
      const mid = left + (wide * cell) / 2;
      const [year, num] = month.split("-");
      const name = new Date(2000, Number(num) - 1).toLocaleString("en", {
        month: "short",
      });
      const label = (text: string, y: number, c = soft) =>
        labels.push({ text, x: mid, y, c, align: "center" });
      label(W < 640 ? name[0] : name.toLowerCase(), floor + 16);
      if (keys[col - 1]?.slice(0, 4) !== year)
        label(W < 640 ? `'${year.slice(2)}` : year, floor + 32, ink);
      label(
        String(ids.length),
        floor - Math.ceil(ids.length / wide) * cell - 8
      );
    });
    return poses;
  }

  /* ---------- moving between views ---------- */

  function send(poses: Pose[], quick = false) {
    const now = performance.now();
    const calm = quick || still.matches;
    settleAt = now;
    tiles.forEach((tile, i) => {
      tile.from = { x: tile.x, y: tile.y, s: tile.s, a: tile.a, c: tile.c };
      tile.to = poses[i];
      const wait = calm
        ? 0
        : (clamp(tile.y, 0, H) / H) * 260 + ((i * 53) % 100) * 2;
      tile.start = now + wait;
      tile.span = calm ? 1 : 820 + ((i * 29) % 100) * 2.4;
      settleAt = Math.max(settleAt, tile.start + tile.span);
    });
  }

  function go(next: View) {
    if (next === view || opening) return;
    spin = null;
    const was = view;
    view = next;
    root!.dataset.view = next;
    root!
      .querySelectorAll<HTMLElement>("[data-den-view]")
      .forEach(b =>
        b.setAttribute("aria-pressed", String(b.dataset.denView === next))
      );
    select(-1, true);
    packets = [];
    waves = [];

    if (was === "list" && stage.hidden) {
      stage.hidden = false;
      fit();
      listPoses().forEach((pose, i) => Object.assign(tiles[i], pose));
      // Keep the scrollbar's space only if it was taking any, or the page jumps.
      if (innerWidth > html.clientWidth) html.style.scrollbarGutter = "stable";
      html.style.overflow = "hidden";
    }
    root!.classList.add("is-lifted", "is-faded");
    root!.classList.toggle("is-away", next !== "list");
    // Rows stay visible while their text fades, then leave the tab order.
    if (next === "list") {
      labels = [];
      ground = [];
      send(listPoses());
    } else {
      send(next === "map" ? mapPoses() : timePoses());
      stage.focus({ preventScroll: true });
    }
    history.replaceState(
      history.state,
      "",
      next === "list" ? location.pathname : `#${next}`
    );
    nextPacket = settleAt + 500;
    wake();
  }

  function land() {
    root!.classList.remove("is-lifted", "is-faded", "is-away");
    stage.hidden = true;
    html.style.overflow = "";
    html.style.scrollbarGutter = "";
    cancelAnimationFrame(frame);
    frame = 0;
  }

  /* ---------- the readout ---------- */

  function legend() {
    const count = posts.filter((_, i) => isRead(i)).length;
    const recent = fresh.filter(Boolean).length;
    return [
      count ? `solid: read, ${count} of ${posts.length}` : "",
      recent ? `glowing: new in the last two weeks, ${recent}` : "",
    ]
      .filter(Boolean)
      .join(" · ");
  }

  function select(i: number, force = false) {
    if (i === active && !force) return;
    active = i;
    activeAt = performance.now();
    const line = (tag: string, text: string) => {
      const el = document.createElement(tag);
      el.textContent = text;
      return el;
    };
    if (i < 0) {
      read.replaceChildren(
        line("b", view === "time" ? "when it was written" : "how it connects"),
        line(
          "p",
          coarse.matches
            ? "Tap a square to see what it links to. Tap it again to open it."
            : "Hover a square to see what it links to. Click to open it."
        ),
        line(
          "div",
          coarse.matches
            ? `${posts.length} posts · ${edges.length} links`
            : "arrows: walk · enter: open · r: random · ?: all keys"
        ),
        line("div", legend())
      );
    } else {
      const post = posts[i];
      read.replaceChildren(
        line("b", post.t),
        line("p", post.d),
        line(
          "div",
          `${post.g} · ${post.m} min · ${post.p} · links to ${post.o.length} · linked from ${inbound[i].length}${isRead(i) ? " · read" : ""}${fresh[i] ? " · new" : ""}`
        )
      );
    }
    stage.style.cursor = i < 0 ? "" : "pointer";
  }

  /* ---------- drawing ---------- */

  /** `open` runs from 0, a solid square, to 1, an outline with a faint fill. */
  function square(
    x: number,
    y: number,
    s: number,
    c: RGB,
    alpha: number,
    open = 0
  ) {
    ctx.fillStyle = css(c, alpha * mix(1, 0.4, open));
    ctx.beginPath();
    ctx.roundRect(x - s / 2, y - s / 2, s, s, Math.min(2.5, s * 0.14));
    ctx.fill();
    if (open <= 0) return;
    const w = Math.min(1.5, s * 0.14);
    ctx.lineWidth = w;
    ctx.strokeStyle = css(c, alpha * open);
    ctx.beginPath();
    ctx.roundRect(
      x - s / 2 + w / 2,
      y - s / 2 + w / 2,
      s - w,
      s - w,
      Math.min(2, s * 0.12)
    );
    ctx.stroke();
  }

  function draw(now: number) {
    const dt = clamp(now - last, 0, 50);
    last = now;
    const ease = 1 - Math.exp(-dt / 70);
    const settled = now >= settleAt;
    const arrive =
      view === "list" ? 0 : clamp((now - settleAt + 350) / 500, 0, 1);

    ctx.globalAlpha = 1;
    ctx.clearRect(0, 0, W, H);

    // Graph paper, and the island names once the squares are nearly home.
    if (arrive > 0) {
      ctx.fillStyle = css(soft, 0.2 * arrive);
      for (const [x, y] of ground) ctx.fillRect(x - 0.5, y - 0.5, 1, 1);
      ctx.font = `700 ${W < 640 ? 9 : 11}px ${font}`;
      for (const label of labels) {
        ctx.textAlign = label.align;
        ctx.fillStyle = css(label.c, arrive * (active >= 0 ? 0.55 : 1));
        ctx.fillText(label.text, label.x, label.y);
      }
    }

    waves = waves.filter(wave => now - wave.at < 1400);

    if (spin && now >= spin.at) {
      const hop = spin.hops[spin.next];
      if (hop === undefined) {
        const last = active;
        spin = null;
        open(last);
      } else {
        select(hop);
        tiles[hop].ping = 1;
        spin.next++;
        // Each hop waits longer than the one before, then it settles.
        spin.at =
          now +
          (spin.next === spin.hops.length ? 420 : 55 + spin.next ** 2 * 5);
      }
    }

    tiles.forEach((tile, i) => {
      const t = clamp((now - tile.start) / tile.span, 0, 1);
      const e = flight(t);
      const { from, to } = tile;
      const arc = Math.sin(t * Math.PI) * tile.bend * 0.35;
      tile.x = mix(from.x, to.x, e) - (to.y - from.y) * arc;
      tile.y = mix(from.y, to.y, e) + (to.x - from.x) * arc;
      tile.s = mix(from.s, to.s, clamp(e, 0, 1));
      tile.a = mix(from.a, to.a, t);
      tile.c = mixRGB(from.c, to.c, t);

      let lift = 0;
      if (settled && pointer && view !== "list") {
        const d = Math.hypot(tile.x - pointer[0], tile.y - pointer[1]);
        lift = Math.max(0, 1 - d / (cell * 3.2)) ** 2;
      }
      if (i === active) lift = 1;
      tile.lift += (lift - tile.lift) * ease;
      tile.ping *= Math.exp(-dt / 260);

      const lit =
        (!matches || matches.has(i)) &&
        (active < 0 || i === active || near[active].has(i));
      tile.dim += ((lit || view === "list" ? 0 : 1) - tile.dim) * ease;
    });

    // Traces from the active post, drawn outward from it.
    ctx.lineJoin = "round";
    if (active >= 0 && settled && !opening) {
      const reach = still.matches ? 1 : clamp((now - activeAt) / 320, 0, 1);
      const grown = 1 - (1 - reach) ** 3;
      ctx.lineWidth = 1.25;
      for (const j of near[active]) {
        ctx.strokeStyle = css(tiles[j].c, 0.75);
        strokePath(ctx, trace(tiles[active], tiles[j]), 0, grown);
        if (reach < 1) tiles[j].ping = Math.max(tiles[j].ping, reach * 0.6);
      }
    }

    // At rest, light runs along real links from one post to another.
    if (view === "map" && settled && !still.matches && !opening) {
      if (now > nextPacket && active < 0 && !matches && edges.length) {
        const [a, b] = edges[Math.floor(Math.random() * edges.length)];
        const path = trace(tiles[a], tiles[b]);
        const len = Math.hypot(
          tiles[a].x - tiles[b].x,
          tiles[a].y - tiles[b].y
        );
        packets.push({ path, a, b, at: now, span: 380 + len * 2.4 });
        tiles[a].ping = 0.6;
        nextPacket = now + 160 + Math.random() * 380;
      }
      packets = packets.filter(packet => {
        const t = (now - packet.at) / packet.span;
        if (t >= 1.35) return false;
        if (t >= 1 && packet.b >= 0) {
          tiles[packet.b].ping = 1;
          packet.b = -1;
        }
        const fade = active < 0 ? 1 : 0.2;
        ctx.lineWidth = 2;
        ctx.strokeStyle = css(tiles[packet.a].c, 0.45 * fade);
        strokePath(ctx, packet.path, Math.max(0, t - 0.35), Math.min(1, t));
        ctx.strokeStyle = css(accent, 0.95 * fade);
        strokePath(ctx, packet.path, clamp(t - 0.07, 0, 1), Math.min(1, t));
        return true;
      });
    }

    tiles.forEach((tile, i) => {
      let { x, y } = tile;
      let glow = tile.ping;
      for (const wave of waves) {
        const dx = x - wave.x;
        const dy = y - wave.y;
        const d = Math.hypot(dx, dy) || 1;
        const off = d - (now - wave.at) * 0.75;
        const force =
          Math.exp(-((off / 42) ** 2)) * (1 - (now - wave.at) / 1400);
        x += (dx / d) * force * 16;
        y += (dy / d) * force * 16;
        glow = Math.max(glow, force * 0.8);
      }
      const found = matches?.has(i) && view !== "list" ? 1 : 0;
      const s =
        tile.s + (cell * 0.95 - tile.s) * Math.max(tile.lift, found * 0.7);
      const alpha = tile.a * mix(1, 0.13, tile.dim);
      const colour = mixRGB(tile.c, ink, Math.min(0.75, glow * 0.75));
      // Read marks and the glow belong to the map, so they arrive with it.
      if (fresh[i] && arrive > 0) {
        const breath = still.matches
          ? 0.7
          : 0.6 + 0.4 * Math.sin(now / 900 + i);
        ctx.shadowColor = css(tile.c, breath * arrive * mix(1, 0.1, tile.dim));
        // A tight halo inside a wide one, or it disappears on the dark ground.
        for (const reach of [1.4, 0.6]) {
          ctx.shadowBlur = cell * reach;
          square(x, y, s, tile.c, alpha);
        }
        ctx.shadowBlur = 0;
        ctx.shadowColor = "transparent";
        // The square itself is redrawn below, so an unread one stays open.
        ctx.fillStyle = css(paper, arrive);
        ctx.fillRect(x - s / 2 + 1, y - s / 2 + 1, s - 2, s - 2);
      }
      const seen = i === active || found || isReadNow[i];
      if (alpha > 0.005)
        square(
          x,
          y,
          s * (1 + glow * 0.18),
          i === active ? accent : colour,
          alpha,
          seen ? 0 : arrive
        );
      if (i === active && !opening) {
        ctx.strokeStyle = css(accent);
        ctx.lineWidth = 1.5;
        const r = s / 2 + 4;
        ctx.strokeRect(x - r, y - r, r * 2, r * 2);
      }
    });

    // The chosen square grows until it is the page.
    if (opening) {
      const t = clamp((now - opening.at) / 460, 0, 1);
      const e = t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2;
      const tile = tiles[opening.i];
      const half = cell / 2;
      const x0 = mix(tile.x - half, 0, e);
      const y0 = mix(tile.y - half, 0, e);
      ctx.fillStyle = css(mixRGB(accent, paper, clamp(t * 1.5 - 0.2, 0, 1)));
      ctx.fillRect(x0, y0, mix(cell, W, e), mix(cell, H, e));
      ctx.strokeStyle = css(accent, 1 - t);
      ctx.lineWidth = 2;
      ctx.strokeRect(x0, y0, mix(cell, W, e), mix(cell, H, e));
      if (t >= 1) {
        navigate(posts[opening.i].h);
        cancelAnimationFrame(frame);
        frame = 0;
        return;
      }
    }

    if (view === "list" && settled) return land();
    frame = requestAnimationFrame(draw);
  }

  function wake() {
    if (frame) return;
    last = performance.now();
    frame = requestAnimationFrame(draw);
  }

  /* ---------- input ---------- */

  function open(i: number) {
    if (i < 0 || opening) return;
    if (still.matches) return void navigate(posts[i].h);
    opening = { i, at: performance.now() };
  }

  function random() {
    if (spin || opening) return;
    const pool = matches?.size
      ? posts.filter((_, i) => matches!.has(i))
      : posts;
    const target = pickRandom(pool.map(post => post.h));
    if (!target) return;
    if (view === "list" || still.matches || performance.now() < settleAt)
      return void navigate(target);
    const hops = Array.from({ length: 7 }, () => {
      const post = pool[Math.floor(Math.random() * pool.length)];
      return posts.indexOf(post);
    });
    spin = {
      hops: [...hops, posts.findIndex(post => post.h === target)],
      next: 0,
      at: performance.now(),
    };
  }

  function hit(x: number, y: number) {
    let best = -1;
    let bestD = cell * 0.72;
    tiles.forEach((tile, i) => {
      if (matches && !matches.has(i)) return;
      const d = Math.max(Math.abs(tile.x - x), Math.abs(tile.y - y));
      if (d < bestD) [best, bestD] = [i, d];
    });
    return best;
  }

  const local = (event: PointerEvent | MouseEvent): Point => {
    const box = stage.getBoundingClientRect();
    return [event.clientX - box.left, event.clientY - box.top];
  };

  stage.addEventListener(
    "pointermove",
    event => {
      if (event.pointerType === "touch" || opening || spin) return;
      pointer = local(event);
      if (performance.now() > settleAt) select(hit(...pointer));
    },
    { signal }
  );
  stage.addEventListener(
    "pointerleave",
    event => {
      // Lifting a finger also "leaves", just before its click arrives.
      if (event.pointerType === "touch") return;
      pointer = null;
      if (!opening && !spin) select(-1);
    },
    { signal }
  );
  let touch = false;
  stage.addEventListener(
    "pointerdown",
    event => (touch = event.pointerType === "touch"),
    { signal }
  );
  stage.addEventListener(
    "click",
    event => {
      if (view === "list" || performance.now() < settleAt || opening || spin)
        return;
      const [x, y] = local(event);
      const i = hit(x, y);
      // A finger cannot hover, so the first tap selects and the second opens.
      if (i >= 0 && (!touch || i === active)) return open(i);
      select(i);
      if (i < 0 && !still.matches) waves.push({ x, y, at: performance.now() });
    },
    { signal }
  );

  function walk(dx: number, dy: number) {
    const allowed = (i: number) => !matches || matches.has(i);
    if (active < 0) {
      let start = -1;
      posts.forEach((_, i) => {
        if (allowed(i) && (start < 0 || near[i].size > near[start].size))
          start = i;
      });
      return select(start);
    }
    const here = tiles[active].to;
    let best = -1;
    let bestScore = Infinity;
    tiles.forEach((tile, i) => {
      if (i === active || !allowed(i)) return;
      const x = tile.to.x - here.x;
      const y = tile.to.y - here.y;
      const ahead = x * dx + y * dy;
      const aside = Math.abs(x * dy) + Math.abs(y * dx);
      if (ahead < 1 || aside > ahead * 1.5) return;
      const score = ahead + aside * 2;
      if (score < bestScore) [best, bestScore] = [i, score];
    });
    if (best >= 0) select(best);
  }

  const ARROWS: Record<string, Point> = {
    ArrowLeft: [-1, 0],
    ArrowRight: [1, 0],
    ArrowUp: [0, -1],
    ArrowDown: [0, 1],
  };

  document.addEventListener(
    "keydown",
    event => {
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      if (document.getElementById("jump")?.hidden === false) return;
      const target = event.target as HTMLElement;
      if (target === filter) {
        if (event.key === "Escape") {
          filter.value = "";
          light();
          filter.blur();
        }
        return;
      }
      if (/^(INPUT|TEXTAREA)$/.test(target.tagName)) return;
      const views: Record<string, View> = { l: "list", m: "map", t: "time" };
      if (event.key === "r") return random();
      // Any other key calls off a random pick that is still hopping.
      const hopping = spin !== null;
      spin = null;
      if (hopping && event.key === "Escape") return;
      if (views[event.key]) return go(views[event.key]);
      if (view === "list") return;
      if (event.key === "Escape") return go("list");
      // Enter on a focused button or link keeps its own meaning.
      if (event.key === "Enter" && !target.closest("a, button"))
        return open(active);
      if (ARROWS[event.key] && !opening) {
        event.preventDefault();
        walk(...ARROWS[event.key]);
      }
    },
    { signal }
  );

  root.querySelectorAll<HTMLElement>("[data-den-view]").forEach(button =>
    button.addEventListener("click", () => go(button.dataset.denView as View), {
      signal,
    })
  );

  root
    .querySelector("[data-den-random]")
    ?.addEventListener("click", random, { signal });
  addEventListener(
    "den:forgot",
    () => {
      done = readSlugs();
      isReadNow = posts.map((_, i) => isRead(i));
      if (active < 0) select(-1, true);
    },
    { signal }
  );

  function light() {
    const words = filter.value
      .trim()
      .toLowerCase()
      .split(/\s+/)
      .filter(Boolean);
    matches = words.length
      ? new Set(
          posts.flatMap((post, i) =>
            words.every(word => post.q.includes(word)) ? [i] : []
          )
        )
      : null;
    rows.forEach((row, i) => {
      if (row) row.hidden = !!matches && !matches.has(i);
    });
    // A heading with nothing left under it goes too.
    for (const group of root!.querySelectorAll("[data-group]")) {
      const left = group.querySelectorAll(".file:not([hidden])").length;
      const title = group.querySelector<HTMLElement>("[data-group-head]");
      const tally = group.querySelector("[data-group-count]");
      if (title) title.hidden = left === 0;
      if (tally) tally.textContent = String(left);
    }
    $<HTMLElement>("empty").hidden = matches?.size !== 0;
    count.textContent = String(matches?.size ?? posts.length);
    if (view !== "list") select(-1);
  }
  filter.addEventListener("input", light, { signal });

  addEventListener(
    "resize",
    () => {
      if (stage.hidden) return;
      fit();
      packets = [];
      nextPacket = performance.now() + 300;
      send(
        view === "map"
          ? mapPoses()
          : view === "time"
            ? timePoses()
            : listPoses(),
        true
      );
      wake();
    },
    { signal }
  );

  const themes = new MutationObserver(() => {
    readColours();
    if (view === "list") return;
    send(view === "map" ? mapPoses() : timePoses(), true);
  });
  themes.observe(html, { attributeFilter: ["data-theme"] });

  teardown = () => {
    gone.abort();
    themes.disconnect();
    cancelAnimationFrame(frame);
    html.style.overflow = "";
    html.style.scrollbarGutter = "";
  };

  const pin = () => {
    // On narrow screens the header sticks under the strip of places.
    const strip = document.querySelector(".side");
    root.style.setProperty(
      "--den-top",
      innerWidth < 1024 && strip
        ? `${(document.querySelector(".bar")?.clientHeight ?? 0) + strip.getBoundingClientRect().height}px`
        : ""
    );
    root.style.setProperty(
      "--den-head-h",
      `${head.getBoundingClientRect().height}px`
    );
  };
  pin();
  addEventListener("resize", pin, { signal });
  const wanted = location.hash.slice(1);
  if (wanted === "map" || wanted === "time") go(wanted);
}

document.addEventListener("astro:page-load", initDen);
document.addEventListener("astro:before-swap", () => {
  teardown?.();
  teardown = undefined;
});
