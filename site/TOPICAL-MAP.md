# Topical map

What this site is about, which page owns which topic, and the internal links that connect them.
This is the artifact the internal links are built from. Edit it when the pages change; do not let it
drift into a list of pages that do not exist.

Scope: one domain, `vivaanvora.tech`, five HTML files, no build step. Written 2026-12-16.

## The site in one line

A developer's portfolio whose one finished project is a research tool for AI agents. Two audiences, in
order: people evaluating AI agents (developers, agent builders) and people evaluating the person
(recruiters, collaborators).

## Pages, and the topic each one owns

| URL | File | Owns | Primary entity | Reader |
| --- | --- | --- | --- | --- |
| `/` | `index.html` | The person: who he is, the five projects in one line each, how to reach him | Vivaan Vora | Recruiter, someone who was sent a link |
| `/sourcerouter` | `sourcerouter.html` | The method: routing a question to sources, scoring evidence, citing it, and the honest limits | sourcerouter | Developer deciding whether to install it |
| `/ai-info` | `ai-info.html` | A plain-language summary of both, written for assistants and crawlers | The site itself | AI crawler, LLM answer engine |
| `/sitemap` | `sitemap.html` | Navigation: every page and section, by hand | — | Anyone lost, plus crawlers |
| `/entitymap.html` | `entitymap.html` | The entity index, generated from `entitymap.json` | All entities | AI systems, RAG pipelines |

## Topic ownership

Three topics, one page each. Nothing is covered twice in depth; the second page links to the first.

1. **The person.** Owned by `/`. Sub-topics: studying CSE (AI and Data Science) at MIT-WPU, Pune;
   building in Python and plain HTML/CSS/JS; what "show their work" means to him. `/ai-info` restates
   these in plain text rather than competing for them.
2. **Evidence routing for AI agents.** Owned by `/sourcerouter`. Sub-topics: which sources answer which
   kind of question, trust scores and their reasons, disagreements between sources, unanswerable
   questions, the free-source constraint, the failure modes. This is the only page with depth, because
   it is the only shipped work.
3. **The other four projects.** Owned by `/` in one line each. They stay on `/` deliberately: none has a
   public repository or a live page worth sending someone to, so a page per project would be a page of
   promises. Motion Lab is the exception and links out to its own live page.

## Internal links, with the anchor text used

Built links, not a wish list. Each one exists in the HTML.

| From | To | Anchor | Why |
| --- | --- | --- | --- |
| `/` (work card) | `/sourcerouter` | `sourcerouter live page` | The one deep link off the portfolio |
| `/` (contact) | `/sourcerouter` | `sourcerouter ↗` | Second path for someone who scrolled past the cards |
| `/` (footer) | `/ai-info` | `AI info` | Machine-facing companion |
| `/` (footer) | `/sitemap` | `Sitemap` | Navigation |
| `/` (footer) | `/entitymap.html` | `EntityMap` | Entity index |
| `/sourcerouter` (footer) | `/` | `Vivaan Vora` | Attribution back to the person; this page had no link home before |
| `/sourcerouter` (footer) | `/ai-info`, `/sitemap`, `/entitymap.html` | same labels | Same companions |
| `/ai-info` | `/`, `/sourcerouter`, `/sitemap`, `/entitymap.html` | page names | The summary must lead to the real pages |
| `/sitemap` | all pages, plus section anchors | page names and section names | Human navigation |
| `/entitymap.html` | `/`, `/sourcerouter`, `/ai-info`, `/sitemap` | page names | Generated from `entitymap.json` |
| every page `<head>` | `/entitymap.json` | `<link rel="entitymap">` | Discovery, per the EntityMap v1.0 spec |

## Keywords, and where they came from

Free sources only: Google's and DuckDuckGo's public autocomplete endpoints, and the titles of the pages
that already rank for the same phrase. Checked 2026-12-16. No volume estimates are claimed, because no
free tool gives honest ones; these are phrases with demonstrated demand, not measured traffic.

| Page | Phrase | Evidence |
| --- | --- | --- |
| `/sourcerouter` | `mcp server`, `mcp server for claude`, `claude code mcp config`, `claude code mcp setup` | Google autocomplete completions for `mcp server for`, `claude code mcp` |
| `/sourcerouter` | `open source mcp server`, `mcp server for documentation` | DuckDuckGo autocomplete for `mcp server cited sources` |
| `/sourcerouter` | `cites sources`, `citation`, `check the sources` | Titles of the MCP servers ranking for "mcp server that cites sources" |
| `/sourcerouter` | `ai agent research assistant` | Google autocomplete for `ai agent research` |
| `/` | `CSE`, `AI and Data Science`, `MIT-WPU`, `Pune` | His own identifying terms; ranking portfolio titles for CS students lead with school, degree and discipline |
| `/` | `developer tools`, `portfolio` | What the page is; used in the title and description, not stuffed into body copy |

Applied to: `<title>`, `<meta name="description">`, the Open Graph and Twitter tags, and the first
heading or lead sentence of each page. Not applied to body copy as repeated phrases.

## Deliberately not built

- **A page per project.** Four of five have no repository and no live URL. A page each would be content
  invented to fill a structure.
- **A blog, notes, or "writing" section.** No posts exist. An empty section is a promise the site cannot
  keep.
- **Keyword landing pages** ("MCP server for Cursor", "AI research tools"). Same trap: they would need
  content that does not exist yet.
- **A second copy of the sourcerouter content on `/`.** The portfolio links to the project page instead.

## Maintenance

1. Change a page, then change its row here if the topic or the links moved.
2. Keep one page per topic. If `/sourcerouter` grows a second topic, that is a new page, not a longer one.
3. `entitymap.json` and `entitymap.html` follow the pages: regenerate with `python3 site/build_entitymap.py`
   after editing the JSON, and keep the quoted chunks word for word.
