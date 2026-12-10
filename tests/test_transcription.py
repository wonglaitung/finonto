from pathlib import Path

from finonto.transcription import verify_transcription

HEADER = "@market A_SHARE\n@unit 元\n@currency CNY\n@period 2024-12-31\n@scope consolidated\n"


def _write(tmp_path: Path, name: str, body: str, dump: str) -> tuple[Path, Path]:
    fixture = tmp_path / f"{name}.txt"
    dump_path = tmp_path / f"{name}_dump.txt"
    fixture.write_text(HEADER + body, encoding="utf-8")
    dump_path.write_text(dump, encoding="utf-8")
    return fixture, dump_path


def test_transcription_verified(tmp_path):
    fixture, dump = _write(
        tmp_path,
        "ok",
        "@page 1\n货币资金 | 1,000\n",
        "===== PAGE 1 =====\n货币资金 五、1 1,000 2,000\n",
    )
    result = verify_transcription(fixture, dump)
    assert result["passed"] is True
    assert result["ok"] == 1


def test_transcription_handles_label_split_by_value(tmp_path):
    fixture, dump = _write(
        tmp_path,
        "split",
        "@page 1\n购建固定资产、无形资产和其他长期资产支付的现金 | 12,931,401,008.84\n",
        "===== PAGE 1 =====\n购建固定资产、无形资产和其他长期\n12,931,401,008.84\n资产支付的现金\n",
    )
    result = verify_transcription(fixture, dump)
    assert result["passed"] is True


def test_transcription_detects_missing_label(tmp_path):
    fixture, dump = _write(
        tmp_path,
        "label",
        "@page 1\n货币资金 | 1,000\n",
        "===== PAGE 1 =====\n现金及现金等价物 1,000\n",
    )
    result = verify_transcription(fixture, dump)
    assert result["passed"] is False
    assert result["failures"][0]["status"] == "label_missing"


def test_transcription_detects_missing_value(tmp_path):
    fixture, dump = _write(
        tmp_path,
        "value",
        "@page 1\n货币资金 | 1,000\n",
        "===== PAGE 1 =====\n货币资金 2,000\n",
    )
    result = verify_transcription(fixture, dump)
    assert result["failures"][0]["status"] == "value_missing"


def test_transcription_detects_missing_page(tmp_path):
    fixture, dump = _write(
        tmp_path,
        "page",
        "@page 2\n货币资金 | 1,000\n",
        "===== PAGE 1 =====\n货币资金 1,000\n",
    )
    result = verify_transcription(fixture, dump)
    assert result["failures"][0]["status"] == "page_missing"
