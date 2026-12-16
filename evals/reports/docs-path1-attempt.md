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

## Attempt 2 (2026-12-17): the token, and a second hop

Both of the things attempt 1 named were added: `GITHUB_TOKEN` (the vault's fine-grained token does
authenticate for a global repository search - `GET /user` returns vivaanjv-lab and `search/repositories`
returns eslint/eslint, 30 requests a minute), and a second hop from the documentation landing page, with
its links scored against the question's terms.

The lookup no longer starves the reader: it runs after every reader has finished, and it is skipped
entirely when no token is set and the GitHub reader came back empty, which is the case where the search
budget is the constraint.

It reached the right site and still not the answer page. Twelve documentation pages were added across
five questions, and none of them is the page the question is answered by:

| question | pages added | the answer the instrument looks for |
|---|---|---|
| docker permission denied | docs.redpanda.com (wrong project) | the Stack Overflow accepted answer |
| pandas SettingWithCopyWarning | pandas dev docs: docstring guide, typing aliases | SO 20625582 |
| reduce Docker image size | thealgorithms-python (wrong project) | SO 57855557 |
| eslint flat config error | eslint.org: CLI reference, plugin migration, donate | eslint.org/.../configure/migration-guide |
| postgres query not using the index | postgresql.org docs index | SO 44436535 |

Back to back, same session, 11 code and troubleshoot questions:

| | before | after |
|---|---|---|
| answers in the pool | 9/11 | 9/11 |
| shown at rank 1 | 2/11 | 2/11 |
| shown in top 3 | 4/11 | 4/11 |
| shown in top 5 | 5/11 | 5/11 |
| MRR (gold in pool) | 0.361 | 0.361 |
| nDCG@5 (gold in pool) | 0.340 | 0.340 |

Not one number moved. Reverted; nothing of it on main.

## What this says about the gap

A documentation tree is deep and the only steering signal a crawl has is the question's terms in anchor
text. That is enough to land on the right *site* (eslint.org, react.dev, postgresql.org, pandas.pydata.org)
and not enough to land on the right *page* - the migration guide sits behind a section index, and the
`use` hook's reference page behind a list of forty hooks. Two hops from a homepage is the wrong shape for
this problem.

The shapes that would fit, in order of how much they depend on the user:

1. A search provider that honours `site:` (Tavily, already wired behind `TAVILY_API_KEY`, free tier).
   This is the user's decision and the only path that finds a specific page inside a site reliably.
2. Read the page the run already has and follow the one link on it that names the answer - i.e. deepen
   an existing result rather than crawl from a homepage. `fetch.read_source` already exists for this.
3. Leave it open and say so in the README, which it already does under "What this does not do".
