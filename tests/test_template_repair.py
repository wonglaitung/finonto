import subprocess
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "repair_spreadsheet_template.py"


def test_repair_template_applies_overrides(tmp_path: Path) -> None:
    blank = tmp_path / "blank.xlsx"
    repaired = tmp_path / "repaired.xlsx"
    repair = tmp_path / "repair.yaml"

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name in ("CFinput", "KeyRatio", "BSinput"):
        wb.create_sheet(name)
    wb["CFinput"]["E1"] = "=E82-[1]BSinput!H80"
    wb["CFinput"]["E79"] = "=[1]BSinput!J80"
    wb["CFinput"]["I5"] = "=I30+#REF!"
    wb["KeyRatio"]["A1"] = "=1/0"
    wb["BSinput"]["H153"] = "=H148/PLinput!H58"
    wb.save(blank)

    repair.write_text(
        """template_id: test_repair\noverrides:\n"""
        """  - {sheet: CFinput, cell: E1, formula: "=E82-BSinput!D80"}\n"""
        """  - {sheet: CFinput, cell: E79, formula: null}\n"""
        """  - {sheet: CFinput, range: "I1:I5", formula: null}\n"""
        """  - {sheet: KeyRatio, range: "A1:B2", formula: null}\n"""
        """  - {sheet: BSinput, cell: H153, formula: null}\n""",
        encoding="utf-8",
    )

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(blank), "--repair", str(repair), "--out", str(repaired)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr

    out = openpyxl.load_workbook(repaired)
    assert out["CFinput"]["E1"].value == "=E82-BSinput!D80"
    assert out["CFinput"]["E79"].value is None
    assert out["CFinput"]["I5"].value is None
    assert out["KeyRatio"]["A1"].value is None
    assert out["BSinput"]["H153"].value is None
