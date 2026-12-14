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

## Deploying

```bash
vercel deploy --prod site
```

Or upload the `site` folder in the Vercel dashboard. The page is one static file, so any static host
works (Cloudflare Pages, Netlify, GitHub Pages) if you would rather move it.
