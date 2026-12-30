"""Which checkout an eval run imports its code from.

`--src` is how a number is compared against an older checkout (`SRC=/tmp/before/src make
eval-baseline`). It only works if that path reaches sys.path before the first `import sourcerouter`:
once the package is in sys.modules a later insert changes nothing, and the run silently grades the
checkout it was launched from. That is what every script here used to do - the import sat at module
level, above the argparse call that reads `--src`. So each script parses its arguments first and calls
`load()` after, and none of them imports the package at module level.

`quality.py` imports `run` as a module, so the choice has to be a call rather than a side effect of
loading a file.
"""
from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent


def checkout_src(src: str = "") -> pathlib.Path:
    """The src/ to import: the one --src names, or this checkout's own for a bare clone."""
    return pathlib.Path(src).expanduser().resolve() if src else (HERE.parent / "src").resolve()


def load(src: str = ""):
    """Put the chosen checkout on sys.path, then import the engine and the re-ranker from it.

    Called after argument parsing and before anything else imports the package. A bare clone (no
    --src) still works: ./src next to evals/ is inserted the same way, so a fresh `git clone` runs
    without an install. A --src that does not hold a package is an error rather than a quiet fallback
    to whatever happens to be installed, because the point of the flag is to grade code you named.
    """
    path = checkout_src(src)
    if src and not (path / "sourcerouter" / "__init__.py").is_file():
        raise SystemExit(f"--src {src}: {path} has no sourcerouter package (point it at a checkout's src/)")
    if path.is_dir():
        sys.path.insert(0, str(path))
    from sourcerouter import engine, rerank
    return engine, rerank


def loaded() -> dict:
    """Where the imported package actually came from, for the report: which code a number grades."""
    import sourcerouter
    return {"src": str(pathlib.Path(sourcerouter.__file__).resolve().parent),
            "version": getattr(sourcerouter, "__version__", "")}
