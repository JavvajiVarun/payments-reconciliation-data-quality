# Automated Payments Reconciliation & Data Quality Workflow

**SQL · Alteryx · Excel · Python**

Reconciles an internal **payments ledger** against a **bank settlement feed**, classifies every break,
prioritises it by dollar value, and produces an Excel exception report and data-quality scorecard
that operations teams can work from directly.

## Result
| Check | Found | Planted in test data |
|---|---:|---:|
| Missing in settlement | 180 | 180 |
| Orphan settlement (not in ledger) | 70 | 70 |
| Amount mismatch | 120 | 120 |
| Currency mismatch | 60 | 60 |
| Late settlement (> 1 day) | 150 | 150 |
| Duplicate settlement rows | 90 | 90 |
| **Matched cleanly** | **24,490** | of 25,000 |

- **100% detection** of planted errors, with a **97.96%** clean match rate
- 56 **P1** exceptions (≥ $50K) surfaced first for ops to fix
- Full run takes **under 1 second**, replacing a manual Excel matching process

## How it works
```
payments_ledger.csv ──────────────────────────────┐
                                                  ▼
settlement_records.csv ─► de-duplicate ─► FULL OUTER JOIN on payment_id
                              │                   │
                     duplicate report     classify: missing / orphan / currency /
                                          amount / late  →  priority P1-P3
                                                  │
                         Excel report: Summary (live formulas) · Exceptions · By Bank
```
The same logic is implemented twice:
- **SQL**: [`sql/reconciliation.sql`](sql/reconciliation.sql) (Snowflake / DuckDB)
- **Alteryx**: tool-by-tool build in [`ALTERYX_WORKFLOW_GUIDE.md`](ALTERYX_WORKFLOW_GUIDE.md), validated against the same counts

## Run it
```bash
pip install -r requirements.txt
python data_generator/generate_data.py   # creates data/ with both CSVs
python run_recon.py                      # runs SQL, validates counts, writes outputs/
```
Open [`outputs/Recon_Exception_Report.xlsx`](outputs/Recon_Exception_Report.xlsx).

## Repo structure
```
├── data_generator/generate_data.py   synthetic ledger + settlement feed with planted errors
├── sql/reconciliation.sql            reconciliation views + DQ scorecard
├── run_recon.py                      local run + validation + Excel report
├── ALTERYX_WORKFLOW_GUIDE.md         Alteryx Designer build steps
└── outputs/                          Excel report, exception CSV, scorecard
```

## Related projects
- [banking-ops-sla-dashboard](https://github.com/YOUR_GITHUB_USERNAME/banking-ops-sla-dashboard): SLA and performance dashboard (SQL, Snowflake, DOMO)
- [ops-volume-forecasting-staffing](https://github.com/YOUR_GITHUB_USERNAME/ops-volume-forecasting-staffing): volume forecast and staffing what-if model

*All data is synthetic. No real customer or bank data is used.*
