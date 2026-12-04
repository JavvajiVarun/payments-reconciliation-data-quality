# Alteryx Workflow Guide

Goal: rebuild the logic in `sql/reconciliation.sql` as an Alteryx Designer workflow and confirm it gives the **same counts** as `run_recon.py`:

| Check | Expected |
|---|---|
| Duplicate settlement rows | 90 |
| Missing in settlement | 180 |
| Orphan settlement | 70 |
| Amount mismatch | 120 |
| Currency mismatch | 60 |
| Late settlement | 150 |
| Matched cleanly | 24,490 |

## 0. Get Alteryx
Download the Alteryx Designer free trial. Also check **Alteryx SparkED**, which offers free licenses to students and independent learners. When you're done, take the free **Alteryx Designer Core certification** exam. It's an easy resume line that matches this JD's keyword.

## 1. Workflow layout (left → right)

```
[Input: payments_ledger.csv] ──► [Select: types] ────────────────────────────┐
                                                                             ▼
[Input: settlement_records.csv] ─► [Select] ─► [Unique: payment_id] ─U─► [Join on payment_id]
                                                       │                 L │   J │   R
                                                       D                   │     │     │
                                                       ▼                   ▼     ▼     ▼
                                            [Summarize: dup count]   Missing  Matched  Orphan
                                                                     in settle   │
                                                                                 ▼
                                                                   [Formula: exception_type,
                                                                    amount_difference, days_late]
                                                                                 ▼
                                                                   [Filter: exception_type != ""]
                                                                                 ▼
[Union: Missing + Orphan + Matched exceptions] ─► [Formula: priority] ─► [Output: Excel, sheet "Exceptions"]
                                      └──► [Summarize: count by exception_type] ─► [Output: sheet "Summary"]
                                      └──► [Cross Tab: bank × type] ─► [Output: sheet "By Bank"]
```

## 2. Tool-by-tool settings

1. **Input Data ×2**: the two CSVs. Tick *First row contains field names*.
2. **Select**: set `value_date`/`settlement_date` to **Date**, `amount` to **Double**.
3. **Unique** (on settlement, key = `payment_id`). **U** output = de-duplicated feed. **D** output = duplicates → **Summarize** (Count) should give **90**.
4. **Join** (Left = ledger, Right = deduped settlement, key = `payment_id`).
   - **L** output → tag `exception_type = "Missing in settlement"` (Formula). Expect **180**.
   - **R** output → tag `"Orphan settlement (not in ledger)"`. Expect **70**.
   - **J** output → matched rows → Formula below.
5. **Formula** on J output:
   ```
   exception_type =
     IF [currency] != [Right_currency] THEN "Currency mismatch"
     ELSEIF ABS([amount] - [Right_amount]) > 0.01 THEN "Amount mismatch"
     ELSEIF DateTimeDiff([settlement_date],[value_date],"days") > 1 THEN "Late settlement"
     ELSE "" ENDIF

   amount_difference = [Right_amount] - [amount]
   days_late         = DateTimeDiff([settlement_date],[value_date],"days")
   ```
6. **Filter**: `[exception_type] != ""`. The False side is clean matches (expect **24,490**).
7. **Union**: Missing + Orphan + matched exceptions.
8. **Formula** `priority`:
   ```
   IF Max([amount],[Right_amount]) >= 50000 THEN "P1"
   ELSEIF Max([amount],[Right_amount]) >= 10000 THEN "P2" ELSE "P3" ENDIF
   ```
9. **Summarize** (Group by exception_type, Count) → scorecard.
10. **Cross Tab** (Group by counterparty_bank, header = exception_type, value = Count).
11. **Output Data** → one `.xlsx` with three sheets (use *Overwrite Sheet or Range*).

## 3. Make it "automation"
- Add a **Text Input + Message tool**: raise a warning if the exception rate is above 3%.
- Optional: wrap the inputs with an **Interface → File Browse** tool so a business user can pick any day's files. That makes it an **Analytic App**, which is a strong interview talking point.
- Use **Browse** tools during build, then remove them before final save.

## 4. Portfolio evidence
- Screenshot the full canvas and the Results window showing the counts above
- Save the workflow as `recon_workflow.yxmd` in this folder and commit it to GitHub
- Resume line: *"Built an Alteryx reconciliation workflow (25K payments/run) that flags 5 exception types with 100% detection on test data, replacing a manual Excel process."*
