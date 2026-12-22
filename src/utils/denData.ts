import { getCollection } from "astro:content";
import postFilter from "./postFilter";
import getSortedPosts from "./getSortedPosts";
import { getCollections, getMemberships } from "./collections";
import { postHref } from "./handbook";
import { getReadingTime } from "./readingTime";
import { layoutDen } from "./denLayout";
import { SITE } from "@/config";

// Every post as a square: where it sits on the map and what it links to.

const LOOSE: Record<string, string> = {
  notes: "field notes",
  journal: "journal",
  "cert-review": "cert reviews",
};

async function build() {
  const posts = getSortedPosts(await getCollection("blog", postFilter));
  const collections = await getCollections();
  const indexOf = new Map(posts.map((post, i) => [post.id, i]));

  const nodes = posts.map((post, i) => {
    const home = getMemberships(post.id, collections)[0];
    const out = new Set<number>();
    for (const [, url] of (post.body ?? "").matchAll(
      /\]\((\/(?:posts|collections)\/[^)#\s]+)/g
    )) {
      const target = indexOf.get(
        url.replace(/\/$/, "").split("/").at(-1) ?? ""
      );
      if (target !== undefined && target !== i) out.add(target);
    }
    return {
      island:
        home?.collection.entry.data.title.toLowerCase() ??
        LOOSE[post.data.category] ??
        post.data.category,
      section: home?.placement.section ?? post.data.tags[0] ?? "",
      out: [...out],
    };
  });

  const cells = layoutDen(nodes);

  const data = posts.map((post, i) => ({
    t: post.data.title,
    d: post.data.description,
    h: postHref(post),
    k: post.data.category,
    g: nodes[i].island,
    m: getReadingTime(post),
    p: post.data.pubDatetime.toLocaleDateString("en-CA", {
      timeZone: SITE.timezone,
    }),
    q: `${post.data.title} ${post.data.description} ${post.data.tags.join(" ")} ${nodes[i].island} ${post.data.category} ${post.data.format ?? ""}`.toLowerCase(),
    o: nodes[i].out,
    x: cells[i].x,
    y: cells[i].y,
  }));

  return { posts, data };
}

let built: ReturnType<typeof build> | undefined;

/** Every page asks for this. A build answers once; dev keeps up with edits. */
export const getDen = () =>
  import.meta.env.DEV ? build() : (built ??= build());
