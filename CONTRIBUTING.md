# Contributing

## Bump the version when behaviour changes

`pip install -U` compares version numbers, not commits. A `git+https://` install that carries the same
version number as the one already in site-packages is reported as "Requirement already satisfied" and the
old code stays - which is exactly how a routing fix reached nobody until the user was told to
`--force-reinstall`.

So every change that alters what the tool does gets a version bump in the same commit:

- **patch** (`0.4.0` -> `0.4.1`): a fix that does not change what a caller sees - a reader that stops
  crashing, a wrong score, a broken fallback.
- **minor** (`0.4.0` -> `0.5.0`): new behaviour a caller can notice - routing, verdicts, a new reader,
  a new field in the response.
- **major** (`0.5.0` -> `1.0.0`): a change that breaks a caller - a renamed field, a removed source, a
  different response shape.

Both places, in the same commit: `pyproject.toml` (`version = "x.y.z"`) and
`src/sourcerouter/__init__.py` (`__version__ = "x.y.z"`). They are the only two; the CLI reads the second
one and prints it for `sourcerouter --version`, and the terminal banner prints it on every run.

Then tag the commit that carries the bump, so there is something to install by name:

```bash
git tag -a v0.4.0 -m "0.4.0: routing, set-level verdicts, unanswered-question demotion"
git push origin v0.4.0
```

Documentation-only commits do not need a bump.
