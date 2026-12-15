# Landing page

`index.html` is the whole page: one file, no framework, no build step, no external requests. It is
deployed at <https://sourcerouter.vercel.app> (Vercel project `sourcerouter`, production target).

## Editing it

Everything is inline. The motion comes from components in the Motion Lab library, adapted rather
than pasted whole, so keep their behaviour if you touch them:

- **Text Reveal** (Motion Lab #07): the `.reveal` wrappers and the `IntersectionObserver` at the top of
  the script. Lines slide out of a mask once, then stay.
- **Hover List** (#116): the source rows. Hover or tap opens a row; the number swings on open.
- **Step Path** (#135): the pipeline line. A dashed SVG path draws itself with scroll progress and the
  dots light as it arrives.
- **Velocity Marquee** (#09): the source band under the hero. It drifts slowly and leans with scroll.

Every one of them has a reduced-motion fallback. Keep that when editing.

## The terminal block

The hero terminal is a real capture, not a mockup. To refresh it:

```bash
sourcerouter ask "Why does Playwright fail with Target closed inside Docker?" --color always > /tmp/run.ansi
python3 site/build_terminal.py /tmp/run.ansi 25
```

Paste the output inside `<pre id="term">`. The first line is the prompt, written by hand.

## Pages beside the two

Five files, all static, all in this folder:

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

`vercel.json` rewrites the clean URLs (`/sitemap`, `/ai-info`) onto their `.html` files.

### Regenerating the EntityMap

```bash
python3 site/build_entitymap.py
```

It reads `entitymap.json` and rewrites `entitymap.html`. Never edit `entitymap.html` by hand: the
specification requires the HTML view to be generated, and the quoted chunks to be word for word from
the pages they cite.

## Deploying

```bash
vercel deploy --prod site
```

Or upload the `site` folder in the Vercel dashboard. The page is one static file, so any static host
works (Cloudflare Pages, Netlify, GitHub Pages) if you would rather move it.
