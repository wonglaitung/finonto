import shutil
from pathlib import Path

import yaml

from finonto.attribution import attribute_all
from finonto.evaluation import load_golden
from finonto.ontology import load_ontology
from finonto.rules import load_rules

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"
ONTOLOGY = load_ontology(ROOT / "ontology" / "credit_core.yaml")
RULES = load_rules(ROOT / "rules" / "rules.yaml")


def test_attribute_real_fixtures_flags_ontology_gap():
    payload = attribute_all(FIXTURES, ONTOLOGY, RULES)
    assert payload["totals"] == {"ontology_gap": 1}
    errors = payload["samples"]["ontology_gap"]["errors"]
    assert errors[0]["type"] == "ontology_gap"
    assert "补 ontology" in errors[0]["suggestion"]


def test_attribute_value_error_has_suggestion(tmp_path):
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
    data["expected"][0]["value"] = 1
    (fixtures / "standard_a.golden.yaml").write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )

    payload = attribute_all(fixtures, ONTOLOGY, RULES)
    errors = payload["samples"]["standard_a"]["errors"]
    value_errors = [e for e in errors if e["type"] == "value_error"]
    assert value_errors
    assert "单位" in value_errors[0]["suggestion"]
