// Find inside the open note. Matches are painted with the Highlight API, so
// the text itself is never rewritten; a browser without it selects the current
// match instead.

type Options = {
  root: HTMLElement;
  article: HTMLElement;
  /** Told which headings have a match under them. */
  onSections: (ids: Set<string>) => void;
  signal: AbortSignal;
};

const lower = (text: string) =>
  text.replace(/\s/g, " ").replace(/\p{Lu}/gu, letter => {
    const small = letter.toLowerCase();
    // Offsets have to survive, so a letter that changes length stays as it is.
    return small.length === letter.length ? small : letter;
  });

export function initFind({ root, article, onSections, signal }: Options) {
  const bar = root.querySelector<HTMLElement>("[data-find]")!;
  const input = bar.querySelector("input")!;
  const count = bar.querySelector<HTMLElement>("[data-find-count]")!;
  const paint = "highlights" in CSS ? CSS.highlights : undefined;

  let nodes: { node: Text; at: number }[] = [];
  let text = "";
  let hits: Range[] = [];
  let now = -1;
  let back: HTMLElement | null = null;

  /** One long string, so a match can run across bold text or code colours. */
  function read() {
    nodes = [];
    text = "";
    const walker = document.createTreeWalker(article, NodeFilter.SHOW_TEXT);
    let block: Element | null = null;
    while (walker.nextNode()) {
      const node = walker.currentNode as Text;
      const parent = node.parentElement!;
      if (parent.closest("button, script, style, .katex-mathml, .heading-link"))
        continue;
      const owner = parent.closest(
        "p, li, pre, td, th, h1, h2, h3, h4, h5, h6, figcaption, summary"
      );
      if (owner !== block) text += "\n";
      block = owner;
      nodes.push({ node, at: text.length });
      text += lower(node.data);
    }
  }

  function place(offset: number, end: boolean): [Text, number] {
    let lo = 0;
    let hi = nodes.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (end ? nodes[mid].at < offset : nodes[mid].at <= offset) lo = mid;
      else hi = mid - 1;
    }
    return [nodes[lo].node, offset - nodes[lo].at];
  }

  function clear() {
    paint?.delete("note-find");
    paint?.delete("note-now");
    hits = [];
    now = -1;
    onSections(new Set());
  }

  function show(i: number) {
    now = i;
    count.textContent = hits.length ? `${i + 1}/${hits.length}` : "none";
    const hit = hits[i];
    if (!hit) return;
    if (paint) paint.set("note-now", new Highlight(hit));
    const box = hit.getBoundingClientRect();
    if (box.top < 120 || box.bottom > innerHeight - 120)
      scrollTo({
        top: scrollY + box.top - innerHeight * 0.4,
        behavior: "instant",
      });
    // A match can sit past the edge of a long command or a wide table.
    const pane = hit.startContainer.parentElement?.closest("pre, table");
    if (pane) {
      const edge = pane.getBoundingClientRect();
      if (box.right > edge.right - 16 || box.left < edge.left + 16)
        pane.scrollLeft += box.left - edge.left - edge.width / 3;
    }
  }

  function search() {
    clear();
    const query = lower(input.value).trim();
    if (query.length < 2) {
      count.textContent = "";
      return;
    }
    for (
      let at = text.indexOf(query);
      at >= 0;
      at = text.indexOf(query, at + query.length)
    ) {
      const range = document.createRange();
      range.setStart(...place(at, false));
      range.setEnd(...place(at + query.length, true));
      if (range.getClientRects().length) hits.push(range);
    }
    paint?.set("note-find", new Highlight(...hits));

    const heads = [...article.querySelectorAll<HTMLElement>("h2[id], h3[id]")];
    const found = new Set<string>();
    let h = -1;
    for (const hit of hits) {
      while (h + 1 < heads.length && hit.comparePoint(heads[h + 1], 0) <= 0)
        h++;
      if (h < 0) continue;
      found.add(heads[h].id);
      // Its parent section too, since long notes list only the h2s.
      const parent = heads.slice(0, h + 1).findLast(el => el.tagName === "H2");
      if (parent) found.add(parent.id);
    }
    onSections(found);

    // Start from where the reader is, not from the top of the note.
    const next = hits.findIndex(hit => hit.getBoundingClientRect().top > 60);
    show(hits.length ? Math.max(0, next) : -1);
  }

  const step = (by: number) => {
    if (hits.length) show((now + by + hits.length) % hits.length);
  };

  function open() {
    if (bar.hidden) {
      back = document.activeElement as HTMLElement | null;
      bar.hidden = false;
      read();
      if (input.value) search();
    }
    input.focus();
    input.select();
  }
  function close() {
    const hit = hits[now];
    bar.hidden = true;
    clear();
    if (!paint && hit) getSelection()?.removeAllRanges();
    back?.focus({ preventScroll: true });
    if (document.activeElement === input) input.blur();
  }

  input.addEventListener("input", search, { signal });
  bar.addEventListener(
    "keydown",
    event => {
      if (event.key === "Escape") close();
      else if (event.key === "Enter" && event.target === input) {
        event.preventDefault();
        step(event.shiftKey ? -1 : 1);
        if (!paint && hits[now]) {
          const selection = getSelection();
          selection?.removeAllRanges();
          selection?.addRange(hits[now].cloneRange());
        }
      }
    },
    { signal }
  );
  bar
    .querySelector("[data-find-prev]")!
    .addEventListener("click", () => step(-1), { signal });
  bar
    .querySelector("[data-find-next]")!
    .addEventListener("click", () => step(1), { signal });
  bar
    .querySelector("[data-find-close]")!
    .addEventListener("click", close, { signal });
  for (const button of root.querySelectorAll("[data-find-open]"))
    button.addEventListener("click", open, { signal });
  signal.addEventListener("abort", clear);

  return { open };
}
