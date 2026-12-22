// A small card for links to other notes, after the pointer rests on one.

type Card = { t: string; d: string; g: string; m: number };

export function initPreviews(
  root: HTMLElement,
  article: HTMLElement,
  cards: Record<string, Card>,
  isRead: (i: number) => boolean,
  signal: AbortSignal
) {
  const card = document.createElement("div");
  card.className = "note-card";
  card.id = "note-card";
  card.role = "tooltip";
  card.hidden = true;
  root.append(card);

  let timer: ReturnType<typeof setTimeout> | undefined;
  let from: HTMLElement | undefined;

  const hide = () => {
    clearTimeout(timer);
    from?.removeAttribute("aria-describedby");
    from = undefined;
    card.hidden = true;
  };

  const show = (link: HTMLElement) => {
    const i = Number(link.dataset.to);
    const data = cards[i];
    if (!data) return;
    const line = (tag: string, text: string) => {
      const el = document.createElement(tag);
      el.textContent = text;
      return el;
    };
    card.replaceChildren(
      line("small", `${data.g} · ${data.m} min${isRead(i) ? " · read" : ""}`),
      line("b", data.t),
      line("p", data.d)
    );
    card.style.setProperty("--c", `var(--i-${data.g.replace(/\s+/g, "-")})`);
    card.hidden = false;
    from = link;
    link.setAttribute("aria-describedby", card.id);

    // A wrapped link has several boxes; the first is where it starts.
    const at = link.getClientRects()[0] ?? link.getBoundingClientRect();
    const below = at.bottom + 10;
    const fits = below + card.offsetHeight < innerHeight - 40;
    card.style.top = `${fits ? below : at.top - card.offsetHeight - 10}px`;
    card.style.left = `${Math.max(12, Math.min(at.left, innerWidth - card.offsetWidth - 24))}px`;
  };

  for (const link of article.querySelectorAll<HTMLElement>("a[data-to]")) {
    link.addEventListener(
      "pointerenter",
      event => {
        if (event.pointerType === "touch") return;
        clearTimeout(timer);
        timer = setTimeout(() => show(link), 300);
      },
      { signal }
    );
    link.addEventListener("pointerleave", hide, { signal });
    link.addEventListener(
      "focus",
      () => link.matches(":focus-visible") && show(link),
      { signal }
    );
    link.addEventListener("blur", hide, { signal });
  }
  addEventListener("scroll", hide, { passive: true, signal });
  document.addEventListener(
    "keydown",
    event => event.key === "Escape" && hide(),
    { signal }
  );
  signal.addEventListener("abort", hide);
}
