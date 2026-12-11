import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("verify_script", ROOT / "scripts" / "verify.py")
assert _spec is not None and _spec.loader is not None
verify_script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verify_script)


def _setup(tmp_path: Path, dump_text: str) -> tuple[Path, Path]:
    fixtures = tmp_path / "fixtures"
    sources = tmp_path / "sources"
    fixtures.mkdir()
    sources.mkdir()
    (fixtures / "sample.txt").write_text(
        "@market A_SHARE\n@unit 元\n@currency CNY\n@period 2024-12-31\n@page 1\n货币资金 | 1,000\n",
        encoding="utf-8",
    )
    (sources / "sample_dump.txt").write_text(dump_text, encoding="utf-8")
    return sources, fixtures


def test_check_sources_passes_verified_fixture(tmp_path):
    sources, fixtures = _setup(tmp_path, "===== PAGE 1 =====\n货币资金 1,000\n")
    assert verify_script._check_sources(sources, fixtures) == 0


def test_check_sources_fails_when_value_is_not_in_dump(tmp_path):
    sources, fixtures = _setup(tmp_path, "===== PAGE 1 =====\n货币资金 2,000\n")
    assert verify_script._check_sources(sources, fixtures) == 1


def test_check_sources_skips_when_no_dump_dir(tmp_path):
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    assert verify_script._check_sources(tmp_path / "missing", fixtures) == 0


def test_check_sources_requires_all_when_strict(tmp_path):
    sources, fixtures = _setup(tmp_path, "===== PAGE 1 =====\n货币资金 1,000\n")
    (fixtures / "orphan.txt").write_text(
        "@market A_SHARE\n@unit 元\n@currency CNY\n@period 2024-12-31\n",
        encoding="utf-8",
    )
    assert verify_script._check_sources(sources, fixtures) == 0
    assert verify_script._check_sources(sources, fixtures, require_all=True) == 1
