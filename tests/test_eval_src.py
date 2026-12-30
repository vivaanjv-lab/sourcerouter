"""`--src` has to choose the code a benchmark grades, in that run's own process.

The runners used to `import sourcerouter` at module level, above the argparse call that reads `--src`.
By the time main() inserted the path, the package was already in sys.modules, so the insert did
nothing: a baseline run graded the checkout it was launched from and reported the number as the older
one's. Nothing caught it, because the wrong answer is a plausible number.

These tests run the runners as separate processes against two throwaway checkouts and assert the
package each one resolved lives inside the checkout it was pointed at. No network, no key: every run
is given an empty case file, so it grades nothing and only reports which code it loaded.
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
EVALS = REPO / "evals"
TIMEOUT = 120


def _checkout(tmp_path: pathlib.Path, name: str, marker: str) -> pathlib.Path:
    """A throwaway checkout: this repo's src/ copied in, carrying its own version string."""
    src = tmp_path / name / "src"
    shutil.copytree(REPO / "src", src)
    (src / "sourcerouter" / "__init__.py").write_text(f'__version__ = "{marker}"\n')
    return src.resolve()


def _run(tmp_path: pathlib.Path, script: str, src: pathlib.Path | None, tag: str) -> dict:
    """One runner, in its own process, grading no cases, writing its report where we can read it."""
    out = tmp_path / f"report-{tag}"
    cases = tmp_path / "no-cases.jsonl"
    cases.write_text("")
    cmd = [sys.executable, str(EVALS / script), "--tag", tag, "--out", str(out), "--cases", str(cases)]
    if src is not None:
        cmd += ["--src", str(src)]
    proc = subprocess.run(cmd, cwd=str(tmp_path), capture_output=True, text=True, timeout=TIMEOUT,
                          env={**os.environ, "PYTHONPATH": ""})
    assert proc.returncode == 0, f"{script} {tag} failed:\n{proc.stdout}\n{proc.stderr}"
    return json.loads((out / f"{tag}.json").read_text())


def _resolved(report: dict) -> pathlib.Path:
    """The package directory the run imported, from the top level of the report."""
    where = report.get("src") or (report.get("summary") or {}).get("src")
    assert where, f"the report does not say which code ran: {sorted(report)}"
    return pathlib.Path(where)


def _marker(report: dict) -> str:
    return report.get("version") or (report.get("summary") or {}).get("version") or ""


def test_run_py_grades_the_checkout_src_names(tmp_path):
    a = _checkout(tmp_path, "checkout-a", "0.0.0-a")
    b = _checkout(tmp_path, "checkout-b", "0.0.0-b")
    first = _run(tmp_path, "run.py", a, "src-a")
    second = _run(tmp_path, "run.py", b, "src-b")
    assert _resolved(first).parent == a, f"graded {_resolved(first)}, wanted {a / 'sourcerouter'}"
    assert _resolved(second).parent == b, f"graded {_resolved(second)}, wanted {b / 'sourcerouter'}"
    assert _marker(first) == "0.0.0-a" and _marker(second) == "0.0.0-b"


def test_relevance_py_grades_the_checkout_src_names(tmp_path):
    a = _checkout(tmp_path, "checkout-a", "0.0.0-a")
    b = _checkout(tmp_path, "checkout-b", "0.0.0-b")
    first = _run(tmp_path, "relevance.py", a, "rel-a")
    second = _run(tmp_path, "relevance.py", b, "rel-b")
    assert _resolved(first).parent == a, f"graded {_resolved(first)}, wanted {a / 'sourcerouter'}"
    assert _resolved(second).parent == b, f"graded {_resolved(second)}, wanted {b / 'sourcerouter'}"
    assert _marker(first) == "0.0.0-a" and _marker(second) == "0.0.0-b"


def test_a_bare_clone_still_grades_its_own_src(tmp_path):
    """No --src, nothing installed: `python evals/run.py` from a fresh clone uses ./src."""
    report = _run(tmp_path, "run.py", None, "own-src")
    assert _resolved(report).parent == (REPO / "src").resolve()


def test_a_missing_src_is_an_error_not_a_silent_fallback(tmp_path):
    """Pointing --src at nothing used to grade whatever was importable and call it the baseline."""
    cases = tmp_path / "no-cases.jsonl"
    cases.write_text("")
    proc = subprocess.run([sys.executable, str(EVALS / "run.py"), "--src", str(tmp_path / "gone"),
                           "--cases", str(cases), "--out", str(tmp_path / "r"), "--tag", "gone"],
                          cwd=str(tmp_path), capture_output=True, text=True, timeout=TIMEOUT,
                          env={**os.environ, "PYTHONPATH": ""})
    assert proc.returncode != 0
    assert "has no sourcerouter package" in proc.stdout + proc.stderr


def test_no_eval_script_imports_the_package_at_module_level(tmp_path):
    """The bug itself: importing a runner must not pull sourcerouter in before --src can be read."""
    for script in ("run", "relevance", "quality", "capture"):
        code = (f"import sys; sys.path.insert(0, {str(EVALS)!r}); import {script}; "
                "print('sourcerouter' in sys.modules)")
        proc = subprocess.run([sys.executable, "-c", code], cwd=str(tmp_path), capture_output=True,
                              text=True, timeout=TIMEOUT, env={**os.environ, "PYTHONPATH": ""})
        assert proc.returncode == 0, f"importing evals/{script}.py failed:\n{proc.stderr}"
        assert proc.stdout.strip() == "False", f"evals/{script}.py imports sourcerouter at module level"
