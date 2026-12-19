# The site: two pages, one folder

Every page is a single static file: no framework, no build step, no external requests.

| File | Served at | What it is |
| --- | --- | --- |
| `index.html` | <https://vivaanvora.tech/> | The portfolio. Hero, the five projects, about, the interactive project viewer, contact. |
| `sourcerouter.html` | <https://vivaanvora.tech/sourcerouter> | The product page: hero and verdict, the replayable run, the two-answer comparison, sources, pipeline, limits, install. |

`vercel.json` rewrites the clean URLs (`/sourcerouter`, `/sitemap`, `/ai-info`) onto their `.html`
files.

## Where it is deployed

Two Vercel projects, both production, neither linked to this repo, so **a push does not deploy**:

| Project | ID | Serves |
| --- | --- | --- |
| `vivaanvora` | `prj_JTf0wKKs3KtA0hQadXmK0x9m6KFA` | `vivaanvora.tech`, `www.vivaanvora.tech` |
| `sourcerouter` | `prj_IZVck881zeX1Y1eKUGVwkyo69tcA` | `sourcerouter.vercel.app` (a mirror of the product page) |

Deploy with `vercel deploy --prod site`, or upload the folder in the dashboard. Both projects have no
git link, so the folder upload is the whole deploy: **every file the pages reference has to be in it**,
including `og-home.png` and `og-sourcerouter.png`, or the social cards 404.

`site/vercel.json` is the config the `vivaanvora` project uses. The `sourcerouter` project runs the
same pages from its own small config, which sends `/ai-info`, `/sitemap` and `/entitymap.html` to the
canonical domain instead of keeping a second copy of them.

## Editing it

Everything is inline. The motion comes from components in the Motion Lab library, adapted rather than
pasted whole, so keep their behaviour if you touch them. All of them fall back under
`prefers-reduced-motion`.

Portfolio (`index.html`):

- **Interactive Grid**: the dot field in the hero, canvas, settles to a still frame when idle.
- **Cursor Tracker** (#06-adjacent spotlight): the soft light that follows the pointer across the hero.
- **Split Text** (#07 Text Reveal on the product page): headings rise out of a mask on scroll.
- **Typing Text**: the "now" line types itself, once.
- **Flip Card**: the at-a-glance card in "The short version"; opens on click or tap, not hover.
- **Velocity Marquee** (#09): the project band under the hero; drifts, leans with scroll.
- **Progress**: the 2px bar at the top of the viewport.
- The project viewer is a tabbed panel that swaps a live tile per project; each tile is drawn from
  saved data (`window.RUNS` for sourcerouter, the backtest numbers for Paperbot).

Product page (`sourcerouter.html`):

- **Text Reveal** (#07): the `.reveal` wrappers and the `IntersectionObserver` at the top of the script.
- **Hover List** (#116): the source rows. Hover or tap opens a row; the number swings on open.
- **Step Path** (#135): the pipeline line. A dashed SVG path draws itself with scroll progress and the
  dots light as it arrives.
- **Velocity Marquee** (#09): the source band under the hero.
- The replay panel steps through a saved run (`window.RUNS`) beat by beat, with a scrub timeline.

## The terminal block

The hero terminal is a real capture, not a mockup. To refresh it:

```bash
sourcerouter ask "Why does Playwright fail with Target closed inside Docker?" --color always > /tmp/run.ansi
python3 site/build_terminal.py /tmp/run.ansi 25
```

Paste the output inside `<pre id="term">`. The first line is the prompt, written by hand.

## Pages beside the two

All static, all in this folder:

| File | Served at | What it is |
| --- | --- | --- |
| `sitemap.xml` | `/sitemap.xml` | Real sitemap for crawlers. Update `lastmod` when a page changes. |
| `robots.txt` | `/robots.txt` | Points at the sitemap and the EntityMap. |
| `sitemap.html` | `/sitemap` | The same map for a person: every page, what it is for, and its sections. |
| `ai-info.html` | `/ai-info` | The facts in plain text for assistants and crawlers: who, what each project is, how to cite. |
| `llms.txt` | `/llms.txt` | Same facts in the llms.txt shape. |
| `entitymap.json` | `/entitymap.json` | Entity index per EntityMap v1.0. |
| `entitymap.html` | `/entitymap.html` | Human and crawler view, **generated** from the JSON. |

`TOPICAL-MAP.md` records which page owns which topic, the internal links built from it, and the
keywords the titles came from. Change a page, change its row there.

### Regenerating the EntityMap

```bash
python3 site/build_entitymap.py
```

It reads `entitymap.json` and rewrites `entitymap.html`. Never edit `entitymap.html` by hand: the
specification requires the HTML view to be generated, and the quoted chunks to be word for word from
the pages they cite.

## Social cards

Both pages carry `og:*` and `twitter:*` tags with `summary_large_image`. The images are real files in
this folder, 1200x630 exactly:

- `og-home.png` for the portfolio
- `og-sourcerouter.png` for the product page

If either image changes, keep the 1200x630 size: the tags declare those dimensions and a mismatch gets
the card cropped. `favicon.svg` is the icon; iOS ignores SVG for a home-screen save, so an
`apple-touch-icon` PNG is still missing.
