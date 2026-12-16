# Reddit


Reddit closed its keyless doors in 2026: unauthenticated `.json` in mid-2026, Old Reddit behind a login in
July, RSS feeds retired on 2026-11-13, and new API credentials stopped being issued in November 2025. So
there are two things to check before trusting a Reddit result.

**Which route answers from here.** One command runs every route on its own, no credentials needed:

```bash
sourcerouter reddit "r/docker permission denied on docker.sock"
```

It prints one line per route (oauth, json, pullpush, arctic, web) with the item count, the time and the
reason each one failed, then which route answered and what that route cannot give. Add `--json` for the
same thing as data. Run it on your own machine: a datacenter IP is refused by routes that answer from a
home connection, so this box is not the test.

**Whether credentials exist.** `sourcerouter reddit` on its own prints the credentials path, whether the
file parses, which fields are there, and whether Reddit accepted them, each failure with the exact step
that fixes it.

Credentials are worth having, because they are the only route that returns live vote and comment counts.
They cannot be created any more: self-service app creation closed in November 2025, and an app made before
then still works until Reddit's January 2027 registration deadline. If you have one, put it where the
reader looks:

```bash
mkdir -p ~/.config/sourcerouter
cat > ~/.config/sourcerouter/reddit.json <<'JSON'
{"client_id": "PASTE_ID_HERE", "client_secret": "PASTE_SECRET_HERE"}
JSON
chmod 600 ~/.config/sourcerouter/reddit.json
```

The client id is the short string under the app's name on <https://www.reddit.com/prefs/apps>, and the
secret is on the line starting `secret`. Point `SOURCEROUTER_REDDIT_CREDS` at another path if you keep it
elsewhere, or set `REDDIT_CLIENT_ID` and `REDDIT_CLIENT_SECRET` in the environment instead. The reader
tries the API first when credentials exist and falls back down the list when they are refused, saying
which route served.

**What each route gives.** The official API: posts, live vote counts, comment counts. The public JSON:
the same shape, and it is the route a home connection usually gets. PullPush and Arctic Shift: real posts
with score and comment counts from their snapshot, no comment threads, and Arctic Shift needs a subreddit
in the question to search by keyword at all. Web search: titles, links and snippets, no votes, no
comments. None of them can post, vote or comment.

## Why it is thin

Reddit closed unauthenticated `.json`
in mid-2026, put Old Reddit behind a login in July 2026, retired RSS feeds on 2026-11-13 ("no replacement"
outside communities you moderate), stopped issuing new API credentials in November 2025, and closes the
public API in March 2027. What is left keyless is the public archives (PullPush, Arctic Shift) and web
search restricted to reddit.com, which gives titles and snippets but no votes and no comments. The reader
names the route that served and puts what that route cannot give under "not checked", so a thin answer
never looks like a full one. `sourcerouter reddit "a question about r/python"` runs every route separately
and prints each one's result, which is the test to run on your own connection: from this project's
datacenter IP on 2026-12-16 every route was refused except web search, including Arctic Shift's own
documented example URL (422 "Timeout. Maybe slow down a bit"). Arctic Shift is only asked when the
question names a subreddit, because its docs say a keyword search over everything times out.
