# AGENTS.md

Rules for working in this repo. The blog's own writing rules live in `CONTENT_FORMATTING.md` and `CONTENT_SYSTEM.md`; read both before editing any post.

## Humanizing pass checklist (src/data/blog/*.md)

When asked to make a post "more human" or to de-robot prose, read the ENTIRE file front to back, every sentence, including the frontmatter `description`, headings, table cells, and code block comments. Do not stop at the sentence the user quotes: treat every user correction as an example of a whole class of problem, and sweep the file for that entire class.

### 1. No announced frames

Never announce that information is coming or that something matters. State the fact directly.

- Wrong: `This matters for two reasons. ...`
- Wrong: `... and the difference matters:`
- Wrong: `The catch, and it is the whole reason this step is fiddly: ...`
- Wrong: `X is the usual trap. ...`
- Wrong: `Here's the thing: ...`, `The reality is ...`, `At the end of the day ...` (filler openers; delete and start at the fact)
- Wrong: `Additionally, ...` / `Moreover, ...` / `Furthermore, ...` as paragraph openers (the AI connective rhythm)
- Wrong: `The mistake is invisible until ...`
- Wrong: `That last row is the one worth internalising.`
- Right: just delete the frame and let the facts stand, or connect plainly (`Pinning bypass does not help if the routing is wrong.`)

### 2. No dramatic fragments or parallel flourishes

- Wrong: `This is the rig.`
- Wrong: `You cannot satisfy a pin. You defeat it, by one of three routes.`
- Wrong: `Each one fails in its own way.`
- Wrong: `Treat every finding as a lead to confirm, not a conclusion.` (the `X, not Y` / `X, never Y` / `It's not just X` / `not only X, but Y` antithesis; state the action or fact plainly)
- Wrong: `faster, cheaper, and more reliable` used as rhythm rather than content (the rule-of-three pad; keep lists that carry real content)
- Wrong: `X is the channel between A and B, and ...` (intro sentence that sets a scene before saying anything)

### 3. No "the one ..." constructions

- Wrong: `is the one to build habits around`
- Wrong: `is the one worth memorizing`
- Wrong: `is the one to remember`
- Right: `Use -s by default.` / state what it does and when to reach for it.

### 4. No rank claims or vague statistics

- Wrong: `the single most useful tool`, `The most useful single command in the list`
- Wrong: `Cleanest option`, `This clears the large majority of apps`
- Wrong: vague qualifiers that stand in for a definition: `lenient apps`, `interesting behaviour`, `important things`
- Wrong: importance adjectives doing no work: `crucial`, `pivotal`, `vital`, `essential`, `significant`
- Wrong: evaluative adjectives standing in for the actual cost: `tedious`, `painless`, `invaluable` (say what makes it slow or error-prone instead)
- Right: `This works for most apps.` / name the concrete benefit instead. Say which apps, and why.

### 5. No personification or cute idioms

- Wrong: `the app refuses to talk`, `never heard of the CA`, `what it sends home`, `the server answers`, `blinds their detection`, `which the app slipped past`, `lands in a directory`, `disarm the pin at the source`
- Right: `the app does not trust the proxy`, `Burp's CA is not in its trust stores`, `what data it sends back`, `the command exits`, ...

### 6. No writerly compressions

- Wrong: `root and jailbreak checks being the classic case` (absolute construction)
- Wrong: `The trade is that ...` → `The downside is that ...`
- Wrong: `Match it to your Python, not the system` (compressed past clarity)
- Wrong: `drop the PEM in place`, `by whichever path fits`, `before worrying about certificates`
- Right: spell the sentence out plainly, even if it gets a few words longer.

### 7. Jargon must be explained on first use

- Wrong: bare `REPL`
- Right: `an interactive console in the process`

### 8. Steps must be actionable

If a numbered step says "drop X into Y", the reader needs to know where X comes from, how it gets there, and why the details matter (e.g. rename to `libfrida-gadget.so` because Android only loads `lib*.so`). If automation exists (`objection patchapk`), lead with it and keep the manual path as a fallback.

### 9. Content rule hard lines (from CONTENT_FORMATTING.md)

- No em dashes anywhere. Ever.
- Avoid: `overwhelmingly`, `composable`, `leverage`, `seamlessly`, `delve`, `robust`, `cutting-edge`, `mental model`, `gotcha`
- No false causation.
- Consistent `you` (default), never mixed with `we`.
- Bullet sub-labels use colons, not dashes.

### 10. Verification

After editing, reread the full file once more, then grep (scoped to that file only, not the repo) for the pattern classes above: em dash, `worth `, `the one to`, `the one worth`, `usual trap`, `catch,`, `fiddly`, `refuses to`, `sends home`, `never heard`, `the piece that`, `that matter`, `disambiguate`, `build habits`, `batteries`, superlatives. Report what was fixed, and say explicitly that the whole file was checked, not just flagged lines.

When the user quotes a phrase as an objection, it is an example of the class, not a request to fix exactly that one instance.

## Technical Explanations and Code Pacing (src/data/blog/*.md)

Match the teaching style of `ai-fgsm.md`, `ai-gradient-evasion.md`, and `ai-evasion.md` when explaining math, algorithms, or code:

- **Explain the real idea directly, not the academic paper's derivation**: do not start with a toy special case (such as a linear binary classifier) just because the paper derived it first if jumping straight to the real multi-class case is simpler. Cut unnecessary math or framework jargon (`pre-softmax logit`, `linearized hyperplane`, `log_softmax` cancellation proofs) unless the reader actually needs it to use the concept.
- **Concrete words over placeholder letters and sign gymnastics**: write prose and formulas with everyday words and real examples (`cat` and `dog`, `estimated distance = points behind ÷ closing speed`, `adversarial = clip(original + ε × sign(gradient), 0, 1)`) rather than abstract symbols (`orig`, `k`, `w'_k`, `f'_k`, `k₀`, `||w||₂²`) or negative-gap sign flips. Do not reuse a symbol for a different concept than the rest of the handbook (for example, do not use `w` for an input gradient when `w` means weights elsewhere).
- **Concrete worked tables**: for any algorithm that compares candidates or updates values, include a small worked example (2 to 4 rows with exact, easy-to-check numbers) showing the real calculation, not just an abstract formula. Avoid degenerate numbers like a length of `1.0` that hide what dividing or scaling actually does.
- **Small, single-purpose code blocks**: split long implementations into short functions (roughly 10 to 30 lines each, one job per function) and explain each piece right before showing it. Keep code variable names aligned with the plain words used in the explanation above (`points_behind`, `closing_speed`, `direction`).
- **Re-ground prerequisite terms inline**: when a section builds on a concept from an earlier note (such as input gradients or L2 length), add a brief plain-language reminder of what it means in this context alongside the link rather than stacking multiple abstractions in a row.

## Figures and Diagrams

Posts under `src/data/blog/<slug>.md` keep their assets in `public/images/<slug>/` and reference them as `![descriptive alt text](/images/<slug>/<file>.svg)`. Two diagram pipelines are used depending on the content:

### 1. Matplotlib figures (plots, geometry, decision boundaries)

- **Script location**: `scripts/figures/<slug_with_underscores>.py` (e.g. `scripts/figures/ai_fgsm.py`).
- **Shared theme**: import `BLUE`, `INK`, `MUTED`, `ORANGE`, `plt`, and `save` from `scripts/figures/style.py`. It sets `svg.fonttype = "path"`, `svg.hashsalt = "novaden"`, light card background (`#f8fafc`), and strips SVG date metadata (`metadata={"Date": None}`) so re-runs stay deterministic.
- **Matching Excalidraw cards**: when a plot sits alongside Excalidraw diagrams on a white card, load `scripts/figures/fonts/nunito-400.ttf` and `nunito-700.ttf` and use `#ffffff` background, `#1e1e1e` ink, `#495057` muted, `#1971c2` blue, and `#e8590c` orange (see `scripts/figures/ai_decision_trees.py`).
- **Run from the repo root**:
  ```bash
  scripts/figures/.venv/bin/python scripts/figures/<script>.py
  ```
- **Output**: writes deterministic `.svg` files directly into `public/images/<slug>/`.

### 2. Excalidraw diagrams (loops, pipelines, conceptual flows, mind maps)

- **Stored as pairs** in `public/images/<slug>/`: `<name>.excalidraw` (editable JSON source, `"version": 2`) alongside `<name>.svg` (exported SVG embedded in the post).
- **Authoring the scene**: generate the `.excalidraw` JSON with a Python script using free text elements (`containerId: null`, `autoResize: false`, fixed `width`, `lineHeight: 1.25`). Avoid the `→` glyph in Nunito (it renders tiny); use arrows or plain words instead.
- **Consistent palette** (matching `public/images/ai-fgsm/ifgsm-loop.excalidraw` and `public/images/ai-gradient-evasion/training-vs-attack.excalidraw`):
  - Canvas background: `#ffffff`
  - Titles and box headers: `Excalifont` (`fontFamily: 5`), size `27` for main title and `21` for section/box headers
  - Body text: `Nunito` (`fontFamily: 6`), size `17.5`, `#1e1e1e`
  - Blue steps (forward pass / normal flow): fill `#e7f5ff`, stroke `#1971c2`
  - Orange steps (attack / update / loop): fill `#fff4e6`, stroke `#e8590c`
  - Purple (optional third track): fill `#f3f0ff`, stroke `#6741d9`
  - Neutral arrows and dashed fixed/footer boxes: stroke `#495057` / `#868e96`, fill `#f8f9fa`
- **Exporting `.excalidraw` to `.svg`** (using headless Chrome over CDP + `@excalidraw/excalidraw@0.18.0` from `esm.sh`, with `exportPadding: 24` as a top-level option):
  ```bash
  node scripts/figures/export_excalidraw.mjs public/images/<slug>/<name>.excalidraw public/images/<slug>/<name>.svg [preview.png]
  ```
- **Visual check**: pass a scratch `[preview.png]` path (outside `public/`) and visually inspect the rendered image to verify there is no text clipping, overlap, or misrouted arrow before finishing.


