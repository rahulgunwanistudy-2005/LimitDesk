import csv
from decimal import Decimal
from io import BytesIO, StringIO

import openpyxl
from pypdf import PdfReader

from limitdesk.demo import DEMO_DATES
from limitdesk.exports import export
from limitdesk.store import Store

from conftest import edit


def test_exports_agree_with_engine_and_golden(tmp_path, raw_files, clean_files):
    store = Store(tmp_path / "db.sqlite")
    original, _ = store.publish(raw_files, DEMO_DATES)
    corrected, _ = store.publish({"current_risk": clean_files["current_risk"]}, None, original, "Corrected two source rows")
    run = store.get(corrected)
    report = run["report"]
    pdf, kind, name = export(run, "pdf")
    assert kind == "application/pdf"
    assert "2026-12-04" in name
    reader = PdfReader(BytesIO(pdf))
    assert len(reader.pages) == 1
    page = reader.pages[0]
    extracted = page.extract_text()
    for value in ("Confirmed breach", "Synthetic portfolio", "105.00%", "92.00", "105.00", "100.00", "-5.00",
                  "13.00", "10.00", "-2.00", "5.00", report["resultDigest"], corrected, "current_risk.csv"):
        assert value in extracted
    blocks = []
    page.extract_text(visitor_text=lambda content, _cm, tm, _font, size: blocks.append((content.strip(), tm[4], tm[5], size)))
    assert all(0 <= x <= float(page.mediabox.width) and 15 <= y <= float(page.mediabox.height)
               for content, x, y, _ in blocks if content)
    raw = store.get(original)
    flags = list(csv.DictReader(StringIO(export(raw, "csv")[0].decode("utf-8-sig"))))
    impacts = {row["Flag"]: row["Known impact USD"] for row in flags}
    assert impacts["DUPLICATE_KEY"] == "20000000.00"
    assert impacts["SOURCE_FX_MISMATCH"] == "3000000.00"
    assert all(raw["report"]["resultDigest"] == row["Result digest"] for row in flags)
    verified = list(csv.DictReader(StringIO(export(run, "csv")[0].decode("utf-8-sig"))))
    assert verified[0]["Flag"] == "NO_OPEN_EXCEPTIONS"
    assert verified[0]["Run ID"] == corrected

    data, _, _ = export(run, "xlsx")
    formulas = openpyxl.load_workbook(BytesIO(data), read_only=True)
    values = openpyxl.load_workbook(BytesIO(data), data_only=True, read_only=True)
    assert formulas.sheetnames == ["Summary", "Inputs", "Sources", "Reconciliation", "Limits", "Movement", "Exceptions", "Review"]
    assert formulas["Summary"]["C14"].value.startswith("=ROUND(SUMIF(")
    assert formulas["Summary"]["C18"].value == "=IF(C16>0,ROUND(C14/C16,4),NA())"
    summary = values["Summary"]
    assert summary["B9"].value == report["resultDigest"]
    assert summary["C13"].value == 92000000
    assert summary["C14"].value == 105000000
    assert summary["C15"].value == 13000000
    assert summary["C16"].value == 100000000
    assert summary["C17"].value == -5000000
    assert summary["C18"].value == 1.05
    assert summary["C19"].value == 5000000
    # Recompute independently from workbook cells, rather than using cached results alone.
    eligible = {"prior_lending": Decimal(0), "current_lending": Decimal(0)}
    for row in values["Sources"].iter_rows(min_row=2, values_only=True):
        if row[0] in eligible and row[17] is not None:
            eligible[row[0]] += Decimal(str(row[17]))
    assert eligible["current_lending"] == Decimal(str(summary["C14"].value))
    assert eligible["prior_lending"] == Decimal(str(summary["C13"].value))
    changes = list(values["Movement"].iter_rows(min_row=2, values_only=True))
    assert sum(Decimal(str(row[4])) for row in changes) == eligible["current_lending"] - eligible["prior_lending"]
    assert sum(Decimal(str(row[7])) for row in changes) == Decimal("5000000")
    assert eligible["current_lending"] / Decimal(str(summary["C16"].value)) == Decimal("1.05")


def test_spreadsheet_formula_injection_is_neutralized(tmp_path, clean_files):
    def hazardous(rows):
        rows[0][0], rows[0][4] = "=HYPERLINK(1)", ""
        return rows
    store = Store(tmp_path / "db.sqlite")
    run_id, _ = store.publish(edit(clean_files, "current_risk", hazardous), DEMO_DATES)
    run = store.get(run_id)
    book = openpyxl.load_workbook(BytesIO(export(run, "xlsx")[0]), read_only=True)
    values = [cell for row in book["Sources"].iter_rows(min_row=2) for cell in row if cell.value == "=HYPERLINK(1)"]
    assert len(values) == 1 and values[0].data_type == "s"
    rows = list(csv.DictReader(StringIO(export(run, "csv")[0].decode("utf-8-sig"))))
    assert any(row["Source records"] == "'=HYPERLINK(1)" for row in rows)
    assert all(not row["Source records"].startswith("=") for row in rows)
