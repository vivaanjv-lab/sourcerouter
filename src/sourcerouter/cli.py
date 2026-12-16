from __future__ import annotations
import argparse, json, sys
from . import engine, router, sandbox, render, __version__


def main(argv=None):
    p = argparse.ArgumentParser(prog="sourcerouter", description="Route a question to the right sources, read them, score trust, show disagreements.")
    p.add_argument("--version", action="version", version=f"sourcerouter {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask", help="research a question")
    a.add_argument("question")
    a.add_argument("--sources", help="comma list to override routing: hn,github,stackoverflow,reddit,youtube,web,social")
    a.add_argument("--json", action="store_true", help="the full result as JSON, for a program")
    a.add_argument("--md", action="store_true", help="the model-facing markdown instead of the terminal view")
    a.add_argument("--color", choices=["auto", "always", "never"], default="auto", help="colour in the terminal view (auto: only when stdout is a terminal)")
    a.add_argument("--no-memory", action="store_true")
    a.add_argument("--routed", action="store_true", help="use only the routed sources, no fallback")
    a.add_argument("--no-deep", action="store_true", help="skip reading result threads for the disagreement check")
    r = sub.add_parser("route", help="show the routing decision only (no network)")
    r.add_argument("question")
    s = sub.add_parser("sandbox", help="clone a repo and run a command in an isolated sandbox (docker, podman or bubblewrap; no network)")
    s.add_argument("repo_url"); s.add_argument("command")
    s.add_argument("--timeout", type=int, default=120)
    s.add_argument("--allow-unsafe-fallback", action="store_true")
    rd = sub.add_parser("read", help="read the content behind a result URL")
    rd.add_argument("url")
    rdx = sub.add_parser("reddit", help="check Reddit credentials, or test which Reddit route answers from this machine")
    rdx.add_argument("question", nargs="?", default="", help="a question to run through every Reddit route (no credentials needed)")
    rdx.add_argument("--json", action="store_true", help="the route-by-route result as JSON")
    rdx.add_argument("--limit", type=int, default=5, help="items to ask each route for (default 5)")
    lg = sub.add_parser("login", help="save a browser session for x / linkedin / instagram (you sign in yourself)")
    lg.add_argument("site", choices=["x", "linkedin", "instagram"])
    args = p.parse_args(argv)
    if args.cmd == "route":
        qt, plan = router.route(args.question)
        print(json.dumps({"type": qt, "sources": [{"source": a, "why": b} for a, b in plan]}, indent=2))
    elif args.cmd == "reddit":
        from .readers import reddit
        if args.question:
            p = reddit.probe(args.question, args.limit)
            print(json.dumps(p, indent=2) if args.json else reddit.probe_text(p))
        else:
            d = reddit.diagnose()
            print(json.dumps(d, indent=2))
            print("\nOK: vote counts and comments will be read through Reddit's API." if d["ok"]
                  else "\nNot configured. Reddit is still read through its public JSON, the public archives "
                       "and web search, without votes or comments. Reddit no longer issues new app "
                       "credentials, so an app made before November 2025 is the only way to get them.")
            print('\nWhich route answers from this machine: sourcerouter reddit "a question about r/python"')
    elif args.cmd == "read":
        from . import fetch
        print(json.dumps(fetch.read_source(args.url), indent=2))
    elif args.cmd == "login":
        from .readers import social
        from playwright.sync_api import sync_playwright
        urls = {"x": "https://x.com/login", "linkedin": "https://www.linkedin.com/login", "instagram": "https://www.instagram.com/accounts/login/"}
        with sync_playwright() as pw:
            br = pw.chromium.launch(headless=False); ctx = br.new_context(); pg = ctx.new_page(); pg.goto(urls[args.site])
            input("Sign in in the opened browser, then press Enter here...")
            import pathlib; pathlib.Path(social.state_path(args.site)).parent.mkdir(parents=True, exist_ok=True)
            ctx.storage_state(path=social.state_path(args.site)); br.close()
        print("saved", social.state_path(args.site))
    elif args.cmd == "ask":
        res = engine.research(args.question, args.sources.split(",") if args.sources else None,
                              use_memory=not args.no_memory, routed=args.routed, deep=not args.no_deep)
        import os as _os
        _os.environ["SOURCEROUTER_COLOR"] = args.color
        if args.json:
            print(json.dumps(res, indent=2))
        elif args.md:
            print(engine.render_markdown(res))
        else:
            print(render.human(res, __version__), end="")
    else:
        print(json.dumps(sandbox.run_repo(args.repo_url, args.command, args.timeout, args.allow_unsafe_fallback), indent=2))


if __name__ == "__main__":
    main()
