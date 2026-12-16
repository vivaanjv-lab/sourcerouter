# The documentation path, attempt 1 (2026-12-17): did not work, not shipped

Goal: reach a project's own documentation, which is where five of the six answers the relevance
instrument could not find actually live (eslint's migration guide, playwright.dev/docker, react.dev,
docs.python.org, kubernetes.io).

Path: a name-restricted GitHub repository lookup for the product (`<term> in:name`, by stars), then the
repository's `homepage`, then follow up to two links on it whose text or href says docs / guide /
reference, and keep a page only if it contains the question's terms. No search index at all, because
DuckDuckGo's HTML endpoint ignores `site:` (measured the same day: `site:react.dev use hook React 19`
returned Oracle Smart View documentation; `site:docs.python.org new REPL 3.13` returned Google News, CNN
and Fox News).

## What the lookup found

The name-restricted lookup is sound when it runs. Verified by hand:

| question term | repository | homepage |
|---|---|---|
| eslint | eslint/eslint | https://eslint.org |
| playwright | microsoft/playwright | https://playwright.dev |
| react | react/react | https://react.dev |
| kubernetes | kubernetes/kubernetes | https://kubernetes.io |

## Why it still failed

1. **It starves the reader it depends on.** GitHub's search API allows 10 requests a minute without a
   token, and the GitHub reader already spends two per question. Two more for the documentation lookup
   pushed the run over the limit: 10 of 11 questions came back with `couldn't read GitHub ... 403`, and
   the documentation lookup itself returned nothing on every question.
2. **One hop is not enough.** Where a page was reached at all (eslint.org), the homepage's documentation
   links lead to the docs landing page, not the page that answers the question; the term check kept
   `eslint.org/donate` and the documentation index, and missed the migration guide, which is two clicks
   deeper.

## The measurement, back to back, same session, 11 code and troubleshoot questions

| | before | after |
|---|---|---|
| answers in the pool | 6/11 | 9/11 |
| shown at rank 1 | 2/11 | 2/11 |
| shown in top 3 | 5/11 | 5/11 |
| shown in top 5 | 5/11 | 5/11 |
| MRR (gold in pool) | 0.583 | 0.370 |
| nDCG@5 (gold in pool) | 0.544 | 0.348 |
| documentation pages added | 0 | **0** |

The pool rate "improved" only because the GitHub reader was starved: with GitHub returning nothing, the
same weak items from other sources survived instead of being outranked. Ordering got worse, and not one
documentation page was added. Reverted; nothing of it is on main.

## What would make it work

- A token. `GITHUB_TOKEN` raises the search limit to 30 a minute authenticated, which is the difference
  between the lookup running and the run 403-ing. The tool already supports the variable.
- A second hop. Follow the docs landing page's own links once more, scoring anchors by the question's
  terms, so the migration guide is reachable instead of the docs index.
- Or a search provider that honours `site:`. Tavily is already wired behind `TAVILY_API_KEY` and has a
  free tier, but that is the user's decision, not this project's.
