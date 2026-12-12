import json
import shutil
from pathlib import Path

import yaml

from finonto.evaluation import (
    baseline_payload,
    dataset_digest,
    evaluate_all,
    load_golden,
)
from finonto.ontology import load_ontology
from finonto.rules import load_rules

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"
ONTOLOGY = load_ontology(ROOT / "ontology" / "credit_core.yaml")
RULES = load_rules(ROOT / "rules" / "rules.yaml")


def test_eval_all_passes():
    report = evaluate_all(FIXTURES, ONTOLOGY, RULES)
    assert report["meta"]["sample_count"] == 51
    assert report["metrics"]["extraction_accuracy"] == 1.0
    assert report["metrics"]["hallucination_rate"] == 0.0
    assert report["metrics"]["traceability"] == 1.0
    assert report["metrics"]["trap_recall"] == 1.0
    assert report["metrics"]["passed_samples"] == report["meta"]["sample_count"]
    assert report["gate"]["passed"] is True
    assert report["regressions"] == []


def test_fixtures_and_goldens_are_paired():
    for directory in (FIXTURES, FIXTURES / "real"):
        txt_stems = {path.stem for path in directory.glob("*.txt")}
        golden_stems = {
            path.name[: -len(".golden.yaml")] for path in directory.glob("*.golden.yaml")
        }
        assert txt_stems == golden_stems, str(directory)


def test_baseline_payload_shape():
    report = evaluate_all(FIXTURES, ONTOLOGY, RULES)
    payload = baseline_payload(report)
    assert set(payload) == {"meta", "samples", "metrics"}
    assert payload["meta"]["dataset_digest"] == dataset_digest(FIXTURES)
    assert all("passed" in sample for sample in payload["samples"].values())


def _copy_sample(tmp_path, mutate_value):
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    shutil.copyfile(FIXTURES / "standard_a.txt", fixtures / "standard_a.txt")
    golden = load_golden(FIXTURES / "standard_a.golden.yaml")
    data = {
        "name": golden.name,
        "market": golden.market,
        "expected": golden.expected,
        "traps": golden.traps,
    }
    data["expected"][0] = dict(data["expected"][0])
    data["expected"][0]["value"] = mutate_value
    (fixtures / "standard_a.golden.yaml").write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    return fixtures


def test_regression_detected(tmp_path):
    fixtures = _copy_sample(tmp_path, mutate_value=1)
    baseline = {
        "meta": {"dataset_digest": dataset_digest(fixtures)},
        "samples": {"standard_a": {"passed": True}},
        "metrics": {},
    }
    baseline_path = tmp_path / "baseline.json"
    baseline_path.write_text(json.dumps(baseline), encoding="utf-8")

    report = evaluate_all(fixtures, ONTOLOGY, RULES, baseline_path=baseline_path)
    assert report["regressions"] == ["standard_a"]
    assert report["gate"]["passed"] is False
    assert any(f["gate"] == "max_regression_rate" for f in report["gate"]["failures"])


def test_dataset_digest_drift_detected(tmp_path):
    baseline = {"meta": {"dataset_digest": "deadbeef"}, "samples": {}, "metrics": {}}
    baseline_path = tmp_path / "baseline.json"
    baseline_path.write_text(json.dumps(baseline), encoding="utf-8")

    report = evaluate_all(FIXTURES, ONTOLOGY, RULES, baseline_path=baseline_path)
    assert report["gate"]["passed"] is False
    assert any(f["gate"] == "dataset_digest" for f in report["gate"]["failures"])


def test_baseline_version_stale_detected(tmp_path):
    baseline = {
        "meta": {
            "dataset_digest": dataset_digest(FIXTURES),
            "ontology_version": "0.1",
            "rules_version": RULES.version,
        },
        "samples": {},
        "metrics": {},
    }
    baseline_path = tmp_path / "baseline.json"
    baseline_path.write_text(json.dumps(baseline), encoding="utf-8")

    report = evaluate_all(FIXTURES, ONTOLOGY, RULES, baseline_path=baseline_path)
    assert report["gate"]["passed"] is False
    assert any(f["gate"] == "ontology_version_stale" for f in report["gate"]["failures"])


def test_dataset_digest_tracks_real_golden(tmp_path):
    fixtures = tmp_path / "fixtures"
    real = fixtures / "real"
    real.mkdir(parents=True)
    shutil.copyfile(FIXTURES / "real" / "byd_2025.txt", real / "byd_2025.txt")
    shutil.copyfile(FIXTURES / "real" / "byd_2025.golden.yaml", real / "byd_2025.golden.yaml")
    before = dataset_digest(fixtures)
    golden = real / "byd_2025.golden.yaml"
    golden.write_text(golden.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert dataset_digest(fixtures) != before
