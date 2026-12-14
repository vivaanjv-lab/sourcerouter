#!/usr/bin/env python3
"""Turn a real `sourcerouter ask --color always` capture into the HTML inside the page's terminal.

The landing page shows actual output, not a mockup, so the terminal block is generated from a
capture rather than typed by hand. Regenerate it whenever the CLI's output changes:

    sourcerouter ask "Why does Playwright fail with Target closed inside Docker?" \
        --color always > /tmp/run.ansi
    python3 site/build_terminal.py /tmp/run.ansi 25 > /tmp/term.html

Then replace the contents of <pre id="term"> with what this prints.
"""
import html
import re
import sys

SGR = re.compile(r"\033\[([0-9;]*)m")
CLASS = {"2": "dim", "36": "acc", "33": "warn", "1": "cmd-line"}


def line_to_html(line: str) -> str:
    out, pos, cls = [], 0, None

    def emit(txt, cls):
        if txt:
            t = html.escape(txt)
            out.append(f'<span class="{cls}">{t}</span>' if cls else t)

    for m in SGR.finditer(line):
        emit(line[pos:m.start()], cls)
        code = m.group(1) or "0"
        cls = None if code == "0" else CLASS.get(code, cls)
        pos = m.end()
    emit(line[pos:], cls)
    return "".join(out)


def main() -> None:
    path = sys.argv[1]
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 25
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().split("\n")[:limit]
    print("\n".join(line_to_html(l) for l in lines))


if __name__ == "__main__":
    main()
