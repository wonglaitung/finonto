from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from finonto.transcription import verify_transcription  # noqa: E402

PY_TARGETS = ["finonto", "tests", "scripts"]
MYPY_TARGETS = ["finonto", "scripts"]


def _ruff() -> list[str]:
    exe = shutil.which("ruff")
    return [exe] if exe else [sys.executable, "-m", "ruff"]


def _mypy() -> list[str]:
    exe = shutil.which("mypy")
    return [exe] if exe else [sys.executable, "-m", "mypy"]


def _run(label: str, command: list[str], env: dict[str, str] | None = None) -> int:
    print(f"\n== {label} ==\n+ {' '.join(command)}", flush=True)
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    return subprocess.run(command, cwd=ROOT, env=full_env, check=False).returncode


def _check_sources(source_dir: Path, fixtures_dir: Path, require_all: bool = False) -> int:
    if not source_dir.exists():
        print(f"\n== source-check ==\n+ skipped (no dump dir: {source_dir})")
        return 0
    verified = 0
    skipped = 0
    failures: list[str] = []
    for fixture in sorted(fixtures_dir.glob("*.txt")):
        dump = source_dir / f"{fixture.stem}_dump.txt"
        if not dump.exists():
            skipped += 1
            continue
        result = cast(dict[str, Any], verify_transcription(fixture, dump))
        if result["passed"]:
            verified += 1
            continue
        for failure in result["failures"]:
            failures.append(
                f"{fixture.name}:{failure['page']} {failure['label']} "
                f"| {failure['value']}: {failure['detail']}"
            )
    if require_all and skipped:
        failures.append(f"{skipped} fixture(s) have no corresponding dump in {source_dir}")
    print(f"\n== source-check ==\n+ verified {verified}, skipped {skipped}")
    for failure in failures:
        print(f"  FAIL {failure}")
    return 1 if failures else 0


def _eval_hash(seed: str) -> str:
    env = dict(os.environ)
    env["PYTHONHASHSEED"] = seed
    result = subprocess.run(
        [sys.executable, "-m", "finonto", "eval", "--json", "--baseline", "eval/baseline.json"],
        cwd=ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr, file=sys.stderr)
        raise RuntimeError(f"eval failed under PYTHONHASHSEED={seed}")
    return hashlib.sha256(result.stdout.encode("utf-8")).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="FinOnto quality gate")
    parser.add_argument("--fix", action="store_true", help="run ruff format and autofix first")
    parser.add_argument("--skip-eval", action="store_true", help="skip the eval gate")
    parser.add_argument(
        "--determinism", action="store_true", help="compare eval output across hash seeds"
    )
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=None,
        help="directory with <fixture>_dump.txt files for source verification",
    )
    args = parser.parse_args(argv)

    if args.fix:
        for label, command in [
            ("format", [*_ruff(), "format", *PY_TARGETS]),
            ("autofix", [*_ruff(), "check", "--fix", *PY_TARGETS]),
        ]:
            code = _run(label, command)
            if code != 0:
                return code

    steps: list[tuple[str, list[str], dict[str, str] | None]] = [
        ("lint", [*_ruff(), "check", *PY_TARGETS], None),
        ("format-check", [*_ruff(), "format", "--check", *PY_TARGETS], None),
        ("typecheck", [*_mypy(), *MYPY_TARGETS], None),
        ("test", [sys.executable, "-m", "pytest", "tests/", "-q"], None),
    ]
    if not args.skip_eval:
        steps.append(
            (
                "eval",
                [sys.executable, "-m", "finonto", "eval", "--baseline", "eval/baseline.json"],
                None,
            )
        )

    for label, command, env in steps:
        code = _run(label, command, env)
        if code != 0:
            print(f"\nFAILED: {label}", file=sys.stderr)
            return code

    source_dir = args.source_dir or ROOT / "fixtures" / "real" / "evidence"
    source_code = _check_sources(
        source_dir, ROOT / "fixtures" / "real", require_all=args.source_dir is None
    )
    if source_code != 0:
        print("\nFAILED: source-check", file=sys.stderr)
        return source_code

    if args.determinism:
        hashes = {seed: _eval_hash(seed) for seed in ("1", "2", "3")}
        print("\n== determinism ==")
        for seed, digest in hashes.items():
            print(f"PYTHONHASHSEED={seed} {digest}")
        if len(set(hashes.values())) != 1:
            print("\nFAILED: eval output differs across hash seeds", file=sys.stderr)
            return 1

    print("\nAll checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
