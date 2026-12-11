from pathlib import Path

from finonto.candidate import CandidateRow, dedupe_rows, match_alias, select_value
from finonto.ontology import load_ontology

ROOT = Path(__file__).resolve().parents[1]
ONTOLOGY = load_ontology(ROOT / "ontology" / "credit_core.yaml")


def test_select_value_ignores_note_numbers():
    assert select_value(["1", "96,772", "143,845"]) == "96,772"
    assert select_value(["24", "38,484,710"]) == "38,484,710"
    assert select_value([]) == ""


def test_match_alias_uses_prefix_and_longest_alias():
    index = ONTOLOGY.alias_index("A_SHARE")
    assert match_alias("货币资金 五、1 1,000", index) == (
        "cash_and_equivalents",
        "货币资金",
    )
    assert match_alias("其中：应收利息 100", index) == (
        "other_receivables",
        "应收利息",
    )
    assert match_alias("其他全面收益 1,000", index) is None


def test_dedupe_rows_prefers_page_with_more_rows():
    rows = [
        CandidateRow("revenue", "Revenue", "100", 7, 100.0),
        CandidateRow("cash_and_equivalents", "Cash", "10", 7, 10.0),
        CandidateRow("revenue", "Revenue", "200", 120, 200.0),
    ]
    result = dedupe_rows(rows)
    assert [row.page for row in result] == [7, 7]
    assert {row.node_id: row.value_base for row in result} == {
        "revenue": 100.0,
        "cash_and_equivalents": 10.0,
    }
