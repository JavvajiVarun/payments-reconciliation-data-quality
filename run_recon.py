"""
Run the reconciliation locally and produce the Excel exception report.

  1. Loads both CSVs into DuckDB and runs sql/reconciliation.sql unchanged
  2. Checks the results against the errors planted by the data generator
  3. Writes outputs/Recon_Exception_Report.xlsx
       - Summary  : DQ scorecard with live Excel formulas (match rate, exception rate)
       - Exceptions: every exception, filterable, P1 rows highlighted
       - By Bank  : exception counts by counterparty bank x type (pivot)

Run:  pip install -r requirements.txt
      python data_generator/generate_data.py
      python run_recon.py
"""
from pathlib import Path
import time
import duckdb
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils.dataframe import dataframe_to_rows
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.formatting.rule import FormulaRule

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
OUT = HERE / "outputs"
OUT.mkdir(exist_ok=True)

t0 = time.perf_counter()
con = duckdb.connect()
con.execute(f"""
CREATE TABLE payments_ledger AS
SELECT * REPLACE (CAST(value_date AS DATE) AS value_date)
FROM read_csv_auto('{(DATA / "payments_ledger.csv").as_posix()}');
CREATE TABLE settlement_records AS
SELECT * REPLACE (CAST(settlement_date AS DATE) AS settlement_date)
FROM read_csv_auto('{(DATA / "settlement_records.csv").as_posix()}');
""")
con.execute((HERE / "sql" / "reconciliation.sql").read_text())

score = con.execute("SELECT * FROM recon_dq_scorecard").df()
report = con.execute("SELECT * FROM recon_exception_report ORDER BY priority, exception_type, payment_id").df()
elapsed = time.perf_counter() - t0

# ---------------------------------------------- validate against planted errors
expected = {"Duplicate settlement rows": 90, "Missing in settlement": 180,
            "Orphan settlement (not in ledger)": 70, "Amount mismatch": 120,
            "Currency mismatch": 60, "Late settlement": 150}
s = score.set_index("metric")["value"]
print(f"{'metric':<36}{'found':>8}{'planted':>9}")
for k, v in s.items():
    exp = expected.get(k, "")
    print(f"{k:<36}{v:>8}{exp:>9}")
    if k in expected:
        assert v == expected[k], f"{k}: found {v}, planted {expected[k]}"
print(f"\nAll planted errors detected. Runtime: {elapsed:.2f}s")

# ---------------------------------------------------------- Excel report
wb = Workbook()
HDR = PatternFill("solid", fgColor="1F3864")
WHITE = Font(color="FFFFFF", bold=True)

ws = wb.active
ws.title = "Summary"
ws["A1"] = "Payments Reconciliation - Data Quality Scorecard"
ws["A1"].font = Font(size=14, bold=True)
ws["A2"] = "Ledger (System A) vs Settlement feed (System B) | Sep-Nov 2026 | synthetic data"
ws["A2"].font = Font(italic=True, color="666666")
ws.append([])
ws.append(["Metric", "Count"])
for c in ws[4]:
    c.fill, c.font = HDR, WHITE
start = 5
for i, (m, v) in enumerate(s.items()):
    ws.cell(row=start + i, column=1, value=m)
    ws.cell(row=start + i, column=2, value=int(v))
r = start + len(s)
rows = {m: start + i for i, m in enumerate(s.index)}
ws.cell(row=r + 1, column=1, value="Total exceptions").font = Font(bold=True)
exc_rows = [rows[k] for k in ["Missing in settlement", "Orphan settlement (not in ledger)",
                              "Amount mismatch", "Currency mismatch", "Late settlement"]]
ws.cell(row=r + 1, column=2, value="=" + "+".join(f"B{x}" for x in exc_rows)).font = Font(bold=True)
ws.cell(row=r + 2, column=1, value="Clean match rate (of ledger)").font = Font(bold=True)
ws.cell(row=r + 2, column=2, value=f"=B{rows['Matched cleanly']}/B{rows['Ledger records']}").number_format = "0.00%"
ws.cell(row=r + 3, column=1, value="Exception rate (of ledger)").font = Font(bold=True)
ws.cell(row=r + 3, column=2, value=f"=B{r+1}/B{rows['Ledger records']}").number_format = "0.00%"
ws.cell(row=r + 4, column=1, value="P1 exceptions (>= $50k)").font = Font(bold=True)
ws.cell(row=r + 4, column=2, value='=COUNTIF(Exceptions!N:N,"P1")')
ws.cell(row=r + 5, column=1, value="Net $ difference on amount mismatches").font = Font(bold=True)
ws.cell(row=r + 5, column=2,
        value='=SUMIF(Exceptions!B:B,"Amount mismatch",Exceptions!L:L)').number_format = '#,##0.00'
ws.cell(row=r + 7, column=1, value=f"Automated run time: {elapsed:.1f} seconds "
        "(manual equivalent estimated at several hours/day)").font = Font(italic=True)
ws.column_dimensions["A"].width = 42
ws.column_dimensions["B"].width = 16

ws2 = wb.create_sheet("Exceptions")
xl = report.copy()
for c in ["value_date", "settlement_date"]:
    xl[c] = pd.to_datetime(xl[c]).dt.date
xl = xl.astype(object).where(xl.notna(), None)
for row in dataframe_to_rows(xl, index=False, header=True):
    ws2.append(row)
last = ws2.max_row
tab = Table(displayName="Exceptions", ref=f"A1:N{last}")
tab.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
ws2.add_table(tab)
ws2.conditional_formatting.add(
    f"A2:N{last}", FormulaRule(formula=['$N2="P1"'], fill=PatternFill("solid", fgColor="F8CBAD")))
for col, w in zip("ABCDEFGHIJKLMN", [12, 32, 10, 14, 18, 12, 14, 9, 9, 13, 13, 13, 9, 9]):
    ws2.column_dimensions[col].width = w
for c in "JKL":
    for cell in ws2[c][1:]:
        cell.number_format = "#,##0.00"
ws2.freeze_panes = "A2"

ws3 = wb.create_sheet("By Bank")
piv = (report.pivot_table(index="counterparty_bank", columns="exception_type",
                          values="payment_id", aggfunc="count", fill_value=0))
piv["Total"] = piv.sum(axis=1)
piv = piv.sort_values("Total", ascending=False).reset_index()
piv["counterparty_bank"] = piv["counterparty_bank"].fillna("(not in ledger)")
for row in dataframe_to_rows(piv, index=False, header=True):
    ws3.append(row)
for c in ws3[1]:
    c.fill, c.font = HDR, WHITE
    c.alignment = Alignment(wrap_text=True)
ws3.column_dimensions["A"].width = 20

wb.save(OUT / "Recon_Exception_Report.xlsx")
report.to_csv(OUT / "recon_exception_report.csv", index=False)
score.to_csv(OUT / "recon_dq_scorecard.csv", index=False)
print("Saved outputs/Recon_Exception_Report.xlsx")
