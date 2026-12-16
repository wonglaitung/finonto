import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "audit_real_fixtures.py"


def test_audit_real_fixtures_counts_passed_and_blocked(tmp_path: Path) -> None:
    fixtures = tmp_path / "real"
    fixtures.mkdir()
    (fixtures / "ok.txt").write_text(
        """@market A_SHARE
@unit 1000000
@currency CNY
@columns 2025-12-31 2024-12-31
@scope consolidated
@page 1
营业收入 | 100 | 90
归属于母公司股东的净利润 | 10 | 9
货币资金 | 20 | 18
""",
        encoding="utf-8",
    )
    (fixtures / "blocked.txt").write_text(
        """@market A_SHARE
@unit 1000000
@currency CNY
@period 2025-12-31
@scope consolidated
@page 1
营业收入 | 100
""",
        encoding="utf-8",
    )
    out = tmp_path / "summary.json"
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--fixtures",
            str(fixtures),
            "--out",
            str(out),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    summary = json.loads(out.read_text(encoding="utf-8"))
    assert summary["total"] == 2
    assert [p["fixture"] for p in summary["passed"]] == ["ok.txt"]
    assert [b["fixture"] for b in summary["blocked"]] == ["blocked.txt"]
