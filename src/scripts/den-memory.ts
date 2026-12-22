// What this browser remembers about the notes: which ones were finished, and
// where a long one was left. It never leaves localStorage.

type Place = { id: string; name: string };

const READ = "den:read";
const PLACE = "den:place";

function load<T>(key: string): Record<string, T> {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "{}") ?? {};
  } catch {
    return {};
  }
}
function save(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Storage can be full or blocked; forgetting is an acceptable outcome.
  }
}

/** A post is remembered by its slug, so its address can change. */
export const slugOf = (href: string) =>
  href.split("#")[0].replace(/\/$/, "").split("/").at(-1) ?? "";

export const readSlugs = () => new Set(Object.keys(load<number>(READ)));

export function markRead(slug: string) {
  save(READ, { ...load<number>(READ), [slug]: Date.now() });
}

export const placeIn = (slug: string): Place | undefined =>
  load<Place>(PLACE)[slug];

export function keepPlace(slug: string, place: Place | null) {
  const places = load<Place>(PLACE);
  if (place) places[slug] = place;
  else delete places[slug];
  save(PLACE, places);
}

export function forgetAll() {
  try {
    localStorage.removeItem(READ);
    localStorage.removeItem(PLACE);
  } catch {
    // Nothing was stored, so there is nothing to remove.
  }
  dispatchEvent(new Event("den:forgot"));
}

/** Any note but the current one, preferring those not read yet. */
export function pickRandom(hrefs: string[], not = "") {
  const read = readSlugs();
  const others = hrefs.filter(href => slugOf(href) !== not);
  const unread = others.filter(href => !read.has(slugOf(href)));
  const pool = unread.length ? unread : others;
  return pool[Math.floor(Math.random() * pool.length)];
}
