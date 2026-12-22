// The reading page. Beside the text there is one tick per section and nothing
// else; the map waits underneath and wakes when the reader gets to it.

import { navigate } from "astro:transitions/client";
import {
  clamp,
  css,
  mix,
  readRGB,
  strokePath,
  trace,
  type RGB,
} from "./den-draw";
import { initFind } from "./note-find";
import { initPreviews } from "./note-preview";
import {
  keepPlace,
  markRead,
  pickRandom,
  placeIn,
  readSlugs,
  slugOf,
} from "./den-memory";

type Node = { t: string; h: string; g: string; x: number; y: number };
type Data = {
  me: number;
  near: number[];
  nodes: Node[];
  cards: Record<string, { t: string; d: string; g: string; m: number }>;
};

let teardown: (() => void) | undefined;

/* ---------- code blocks ---------- */

function addCopyButtons(article: HTMLElement) {
  for (const pre of article.querySelectorAll<HTMLElement>("pre")) {
    if (pre.parentElement?.classList.contains("code-wrap")) continue;
    const wrap = document.createElement("div");
    wrap.className = "code-wrap relative";
    pre.before(wrap);
    wrap.append(pre);
    pre.tabIndex = 0;
    const button = document.createElement("button");
    button.type = "button";
    button.className =
      "copy-code absolute end-2 top-2 rounded-md border border-border bg-card px-2 py-1 font-app text-xs leading-4 text-foreground hover:text-accent";
    button.textContent = "Copy";
    wrap.append(button);
    button.addEventListener("click", async () => {
      await navigator.clipboard.writeText(
        pre.querySelector("code")?.innerText ?? ""
      );
      button.textContent = "Copied";
      setTimeout(() => (button.textContent = "Copy"), 700);
    });
  }
}

/** A quiet # after each heading, for linking straight to a section. */
function addHeadingLinks(article: HTMLElement) {
  for (const heading of article.querySelectorAll("h2, h3, h4, h5, h6")) {
    if (!heading.id || heading.querySelector(".heading-link")) continue;
    heading.classList.add("group");
    const link = document.createElement("a");
    link.className =
      "heading-link ms-2 no-underline opacity-75 md:opacity-0 md:group-hover:opacity-100 md:focus:opacity-100";
    link.href = `#${heading.id}`;
    link.ariaLabel = "Link to this section";
    link.textContent = "#";
    heading.append(link);
  }
}

/* ---------- contents ---------- */

function trackSections(
  root: HTMLElement,
  article: HTMLElement,
  signal: AbortSignal
) {
  const toc = root.querySelector<HTMLElement>("[data-note-toc]");
  const list = toc?.querySelector("details");
  if (list) {
    // One list: a panel beside the ticks when wide, a fold above the text
    // when not.
    const wide = matchMedia("(min-width: 1280px)");
    const sync = () => (list.open = wide.matches);
    sync();
    wide.addEventListener("change", sync, { signal });
  }
  const rows = [
    ...(toc?.querySelectorAll<HTMLElement>("[data-section]") ?? []),
  ];
  const ticks = [...(toc?.querySelectorAll<HTMLElement>("[data-tick]") ?? [])];
  const heads = rows.map(row => document.getElementById(row.dataset.section!));

  const slug = slugOf(location.pathname);
  const resume = root.querySelector<HTMLAnchorElement>("[data-resume]");
  const left = placeIn(slug);
  if (resume && left && !location.hash && document.getElementById(left.id)) {
    resume.href = `#${left.id}`;
    resume.textContent = `continue from “${left.name}”`;
    resume.hidden = false;
  }

  // Finished means the end was on screen, and not within seconds of arriving.
  const start = performance.now();
  let finished = false;
  let scrolled = false;
  const finish = () => {
    if (finished || document.visibilityState !== "visible") return;
    if (performance.now() - start < 8000) return;
    if (article.getBoundingClientRect().bottom > innerHeight + 40) return;
    finished = true;
    markRead(slug);
    keepPlace(slug, null);
    const done = root.querySelector<HTMLElement>("[data-done]");
    if (done) done.hidden = false;
  };
  const timer = setTimeout(finish, 8100);
  signal.addEventListener("abort", () => clearTimeout(timer));
  document.addEventListener("visibilitychange", finish, { signal });

  let current = -1;
  let queued = false;
  const update = () => {
    queued = false;
    root.classList.toggle("is-reading", scrollY > 160);
    finish();
    const line = innerHeight * 0.3;
    let at = -1;
    heads.forEach((head, i) => {
      if (head && head.getBoundingClientRect().top < line) at = i;
    });
    if (at === current) return;
    for (const set of [rows, ticks]) {
      set[current]?.classList.remove("is-current");
      set[at]?.classList.add("is-current");
    }
    current = at;
    const head = heads[at];
    // The first section is the top of the note, which needs no bookmark.
    if (at > 0 && head && !finished)
      keepPlace(slug, {
        id: head.id,
        name: rows[at].textContent?.trim() ?? "",
      });
    else if (at === 0 && scrolled) keepPlace(slug, null);
  };
  const queue = (event?: Event) => {
    if (event?.type === "scroll") scrolled = true;
    if (queued) return;
    queued = true;
    requestAnimationFrame(update);
  };
  addEventListener("scroll", queue, { passive: true, signal });
  addEventListener("resize", queue, { passive: true, signal });
  toc?.addEventListener(
    "pointerenter",
    () => {
      const row = rows[current];
      if (row && list) list.scrollTop = row.offsetTop - list.clientHeight / 2;
    },
    { signal }
  );
  update();
}

/* ---------- the map ---------- */

function drawMap(root: HTMLElement, data: Data, signal: AbortSignal) {
  const box = root.querySelector<HTMLElement>("[data-note-map]");
  const canvas = box?.querySelector("canvas");
  if (!box || !canvas) return;
  const { me, near, nodes } = data;
  const ctx = canvas.getContext("2d")!;
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const linked = new Set(near);
  const islands = [...new Set(nodes.map(node => node.g))].map(name => {
    const mine = nodes.filter(node => node.g === name);
    return {
      name,
      x: mine.reduce((sum, node) => sum + node.x, 0) / mine.length,
      y: Math.min(...mine.map(node => node.y)),
    };
  });

  let W = 0;
  let H = 0;
  let focus = -1;
  let frame = 0;
  let last = 0;
  let born = 0;
  let cam = { x: 0, y: 0, z: 0 };
  let aim = cam;
  const glow = nodes.map(() => 0);

  let accent: RGB = [0, 0, 0];
  let ink = accent;
  let soft = accent;
  let paper = accent;
  let font = "monospace";
  let tint = new Map<string, RGB>();
  const readColours = () => {
    const style = getComputedStyle(root);
    accent = readRGB(style, "--accent");
    ink = readRGB(style, "--foreground");
    soft = readRGB(style, "--soft");
    paper = readRGB(style, "--background");
    font = style.getPropertyValue("--font-mono") || font;
    tint = new Map(
      islands.map(({ name }) => [
        name,
        readRGB(style, `--i-${name.replace(/\s+/g, "-")}`),
      ])
    );
  };
  readColours();

  /** A camera that holds the given squares, within a readable zoom. */
  function frameOn(ids: number[], lo: number, hi: number) {
    const xs = ids.map(i => nodes[i].x);
    const ys = ids.map(i => nodes[i].y);
    const [x0, x1] = [Math.min(...xs), Math.max(...xs)];
    const [y0, y1] = [Math.min(...ys), Math.max(...ys)];
    const fit = Math.min((W - 70) / (x1 - x0 + 1), (H - 90) / (y1 - y0 + 1));
    return {
      x: (x0 + x1) / 2,
      y: (y0 + y1) / 2,
      z: clamp(fit, Math.min(lo, W / 50), hi),
    };
  }
  const rest = () => frameOn([me, ...near], 7, clamp(W / 17, 15, 44));
  const at = (i: number) => ({
    x: W / 2 + (nodes[i].x - cam.x) * cam.z,
    y: H / 2 + (nodes[i].y - cam.y) * cam.z,
  });

  function size() {
    W = box!.clientWidth;
    H = box!.clientHeight;
    const dpr = Math.min(devicePixelRatio || 1, 2);
    canvas!.width = Math.round(W * dpr);
    canvas!.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    aim = focus < 0 ? rest() : frameOn([me, focus], 7, 26);
  }

  function draw(now: number) {
    const dt = clamp(now - last, 0, 50);
    last = now;
    const calm = still.matches;
    // The opening move is a slow fall from the whole map onto this note.
    const pace = calm ? 1 : 1 - Math.exp(-dt / (now - born < 1600 ? 260 : 150));
    cam = {
      x: mix(cam.x, aim.x, pace),
      y: mix(cam.y, aim.y, pace),
      z: mix(cam.z, aim.z, pace),
    };
    const grown = calm ? 1 : clamp((now - born - 500) / 700, 0, 1);
    let busy =
      grown < 1 ||
      Math.abs(cam.x - aim.x) + Math.abs(cam.y - aim.y) > 0.01 ||
      Math.abs(cam.z - aim.z) > 0.01;

    ctx.clearRect(0, 0, W, H);
    const self = at(me);

    ctx.lineJoin = "round";
    for (const i of linked) {
      const lit = focus < 0 || focus === i;
      ctx.lineWidth = focus === i ? 2 : 1.25;
      ctx.strokeStyle = css(tint.get(nodes[i].g)!, lit ? 0.8 : 0.18);
      strokePath(ctx, trace(self, at(i)), 0, 1 - (1 - grown) ** 3);
    }
    if (focus >= 0 && focus !== me && !linked.has(focus)) {
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 4]);
      ctx.strokeStyle = css(soft, 0.7);
      strokePath(ctx, trace(self, at(focus)), 0, 1);
      ctx.setLineDash([]);
    }

    nodes.forEach((node, i) => {
      const want = i === me || i === focus ? 1 : linked.has(i) ? 0.75 : 0;
      glow[i] = calm ? want : mix(glow[i], want, 1 - Math.exp(-dt / 90));
      if (Math.abs(glow[i] - want) > 0.01) busy = true;
      const { x, y } = at(i);
      if (x < -30 || y < -30 || x > W + 30 || y > H + 30) return;
      const s = cam.z * mix(0.56, 0.84, glow[i]);
      const faded = focus >= 0 && focus !== i && i !== me ? 0.55 : 1;
      ctx.fillStyle = css(
        i === me ? accent : tint.get(node.g)!,
        i === me ? 1 : mix(0.24, 1, glow[i]) * faded
      );
      ctx.beginPath();
      ctx.roundRect(x - s / 2, y - s / 2, s, s, Math.min(2.5, s * 0.14));
      ctx.fill();
    });

    ctx.lineWidth = 1.5;
    ctx.strokeStyle = css(accent);
    const r = cam.z * 0.42 + 4;
    ctx.strokeRect(self.x - r, self.y - r, r * 2, r * 2);

    ctx.font = `700 10px ${font}`;
    ctx.textAlign = "center";
    for (const { name, x, y } of islands) {
      ctx.fillStyle = css(tint.get(name)!, 0.9);
      ctx.fillText(
        name,
        W / 2 + (x - cam.x) * cam.z,
        H / 2 + (y - cam.y) * cam.z - cam.z / 2 - 8
      );
    }

    if (focus >= 0) {
      const { x, y } = at(focus);
      ctx.font = `500 12px ${font}`;
      let text = nodes[focus].t;
      while (text.length > 4 && ctx.measureText(text).width > W - 44)
        text = `${text.slice(0, -2).trimEnd()}…`;
      const w = ctx.measureText(text).width + 18;
      const left = clamp(x - w / 2, 8, Math.max(8, W - w - 8));
      const under = y + cam.z / 2 + 10;
      const top = under + 26 > H - 6 ? y - cam.z / 2 - 36 : under;
      ctx.fillStyle = css(paper);
      ctx.strokeStyle = css(tint.get(nodes[focus].g)!);
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.roundRect(left, top, w, 26, 3);
      ctx.fill();
      ctx.stroke();
      ctx.textAlign = "left";
      ctx.fillStyle = css(ink);
      ctx.fillText(text, left + 9, top + 17);
    }

    // Nothing moves while someone is reading: the loop stops once settled.
    frame = busy ? requestAnimationFrame(draw) : 0;
  }
  const wake = () => {
    if (frame) return;
    last = performance.now();
    frame = requestAnimationFrame(draw);
  };

  function look(i: number, move = true) {
    if (i === focus) return;
    focus = i;
    if (i < 0) aim = rest();
    else if (move) aim = frameOn([me, i], 7, 26);
    wake();
  }

  for (const link of root.querySelectorAll<HTMLElement>("a[data-node]")) {
    const i = Number(link.dataset.node);
    for (const type of ["pointerenter", "focus"])
      link.addEventListener(type, () => look(i), { signal });
    for (const type of ["pointerleave", "blur"])
      link.addEventListener(type, () => look(-1), { signal });
  }

  const hit = (event: MouseEvent) => {
    const area = box.getBoundingClientRect();
    const px = event.clientX - area.left;
    const py = event.clientY - area.top;
    let best = -1;
    let bestD = Math.max(7, cam.z * 0.6);
    nodes.forEach((_, i) => {
      const p = at(i);
      const d = Math.max(Math.abs(p.x - px), Math.abs(p.y - py));
      if (d < bestD) [best, bestD] = [i, d];
    });
    return best;
  };
  // Pointing at the map itself never moves it: the target would run away.
  canvas.addEventListener(
    "pointermove",
    event => {
      if (event.pointerType === "touch") return;
      const i = hit(event);
      canvas.style.cursor = i >= 0 && i !== me ? "pointer" : "";
      if (i !== focus) {
        focus = i;
        wake();
      }
    },
    { signal }
  );
  canvas.addEventListener(
    "pointerleave",
    event => event.pointerType !== "touch" && look(-1),
    { signal }
  );
  let touch = false;
  canvas.addEventListener(
    "pointerdown",
    event => (touch = event.pointerType === "touch"),
    { signal }
  );
  canvas.addEventListener(
    "click",
    event => {
      const i = hit(event);
      if (touch && i !== focus) return look(i, false);
      if (i >= 0 && i !== me) navigate(nodes[i].h);
    },
    { signal }
  );

  const resized = new ResizeObserver(() => {
    size();
    if (born) wake();
  });
  resized.observe(box);
  // The camera's fall onto this note plays when the reader arrives at it.
  const seen = new IntersectionObserver(
    entries => {
      if (!entries.some(entry => entry.isIntersecting)) return;
      seen.disconnect();
      size();
      born = performance.now();
      cam = still.matches ? aim : frameOn([...nodes.keys()], 1, 40);
      wake();
    },
    { threshold: 0.4 }
  );
  seen.observe(box);
  const themed = new MutationObserver(() => {
    readColours();
    if (born) wake();
  });
  themed.observe(document.documentElement, { attributeFilter: ["data-theme"] });
  signal.addEventListener("abort", () => {
    resized.disconnect();
    seen.disconnect();
    themed.disconnect();
    cancelAnimationFrame(frame);
  });
}

/* ---------- setup ---------- */

function initNote() {
  teardown?.();
  teardown = undefined;
  const root = document.querySelector<HTMLElement>("[data-note]");
  const article = document.getElementById("article");
  if (!root || !article) return;
  const gone = new AbortController();
  teardown = () => gone.abort();

  addCopyButtons(article);
  addHeadingLinks(article);
  trackSections(root, article, gone.signal);
  const data: Data = JSON.parse(
    document.getElementById("note-data")?.textContent ?? "{}"
  );
  drawMap(root, data, gone.signal);

  // Links in the text that lead to another note get a card.
  const bySlug = new Map(data.nodes.map((node, i) => [slugOf(node.h), i]));
  for (const link of article.querySelectorAll<HTMLAnchorElement>(
    'a[href^="/posts/"], a[href^="/collections/"]'
  )) {
    const url = new URL(link.href);
    const i = bySlug.get(slugOf(url.pathname));
    if (i === undefined) continue;
    link.dataset.to = String(i);
  }
  const read = readSlugs();
  initPreviews(
    root,
    article,
    data.cards,
    i => read.has(slugOf(data.nodes[i].h)),
    gone.signal
  );

  for (const nav of root.querySelectorAll<HTMLElement>("[data-steps]")) {
    const name = nav.querySelector<HTMLElement>("[data-step-name]")!;
    for (const step of nav.querySelectorAll<HTMLElement>("[data-step]")) {
      const show = () => (name.textContent = step.dataset.step!);
      const hide = () => (name.textContent = name.dataset.rest!);
      step.addEventListener("pointerenter", show);
      step.addEventListener("focus", show);
      step.addEventListener("pointerleave", hide);
      step.addEventListener("blur", hide);
    }
  }

  const find = initFind({
    root,
    article,
    signal: gone.signal,
    onSections: ids => {
      for (const el of root.querySelectorAll<HTMLElement>(
        "[data-section], [data-tick]"
      ))
        el.classList.toggle(
          "has-hit",
          ids.has(el.dataset.section ?? el.dataset.tick!)
        );
    },
  });

  document.addEventListener(
    "keydown",
    event => {
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      if (/^(INPUT|TEXTAREA)$/.test((event.target as HTMLElement).tagName))
        return;
      if (document.getElementById("jump")?.hidden === false) return;
      const to = (name: string) =>
        root.querySelector<HTMLAnchorElement>(`[data-${name}]`)?.href;
      const keys: Record<string, string | undefined> = {
        m: "/#map",
        n: to("next"),
        p: to("prev"),
        r:
          event.key === "r"
            ? pickRandom(
                data.nodes.map(node => node.h),
                slugOf(location.pathname)
              )
            : undefined,
      };
      if (event.key === "f") {
        event.preventDefault();
        find.open();
      } else if (keys[event.key]) navigate(keys[event.key]!);
    },
    { signal: gone.signal }
  );
}

document.addEventListener("astro:page-load", initNote);
document.addEventListener("astro:before-swap", () => {
  teardown?.();
  teardown = undefined;
});
