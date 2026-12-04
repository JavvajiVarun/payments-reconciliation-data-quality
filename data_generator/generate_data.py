"""
Synthetic payments data for a ledger-vs-settlement reconciliation.

Creates in ../data/:
  payments_ledger.csv     - internal payments ledger        ("System A")
  settlement_records.csv  - bank/custodian settlement feed  ("System B")

Planted errors (the reconciliation must find exactly these):
  missing in settlement = 180, amount mismatch = 120, late settlement = 150,
  duplicate settlement rows = 90, currency mismatch = 60, orphan settlements = 70

Run:  python data_generator/generate_data.py      (deterministic, seed=42)
"""
from pathlib import Path
import numpy as np
import pandas as pd

SEED = 42
rng = np.random.default_rng(SEED)
OUT = Path(__file__).resolve().parent.parent / "data"
OUT.mkdir(exist_ok=True)

# ---------------------------------------------------------- payments ledger
N_PAY = 25_000
pay_days = pd.date_range("2026-09-01", "2026-11-30", freq="B")
value_dates = rng.choice(pay_days, size=N_PAY)
ledger = pd.DataFrame({
    "payment_id": [f"P{i:08d}" for i in range(1, N_PAY + 1)],
    "value_date": pd.to_datetime(value_dates),
    "client_id": [f"CL{x:05d}" for x in rng.integers(1, 1800, N_PAY)],
    "payment_type": rng.choice(["Wire", "ACH", "RTP", "Book Transfer"], N_PAY,
                               p=[0.35, 0.45, 0.08, 0.12]),
    "currency": rng.choice(["USD", "EUR", "GBP", "CAD"], N_PAY, p=[0.82, 0.09, 0.05, 0.04]),
    "amount": np.round(rng.lognormal(9.2, 1.4, N_PAY), 2),
    "counterparty_bank": rng.choice(
        ["JPMorgan Chase", "Bank of America", "Wells Fargo", "Citibank", "PNC",
         "Truist", "BNY", "State Street"], N_PAY),
})

settle = ledger.rename(columns={"value_date": "settlement_date"}).copy()
settle["settlement_ref"] = ["S" + pid[1:] for pid in settle["payment_id"]]
settle["settlement_date"] = settle["settlement_date"]

idx = np.arange(N_PAY)
rng.shuffle(idx)
cut = iter(np.split(idx, np.cumsum([180, 120, 150, 90, 60])))
missing_in_settle, amt_mismatch, late, dup, ccy_mismatch, _rest = [next(cut) for _ in range(6)]

settle.loc[amt_mismatch, "amount"] = np.round(
    settle.loc[amt_mismatch, "amount"] * rng.uniform(0.9, 1.1, len(amt_mismatch)), 2)
settle.loc[late, "settlement_date"] = settle.loc[late, "settlement_date"] + pd.to_timedelta(
    rng.integers(2, 6, len(late)), unit="D")
settle.loc[ccy_mismatch, "currency"] = np.where(
    ledger.loc[ccy_mismatch, "currency"].eq("USD"), "EUR", "USD")
dups = settle.loc[dup].copy()
settle = settle.drop(index=missing_in_settle)
settle = pd.concat([settle, dups], ignore_index=True)

# orphan settlements that have no ledger entry
orph = 70
orphans = pd.DataFrame({
    "payment_id": [f"P{i:08d}" for i in range(90_000_001, 90_000_001 + orph)],
    "settlement_ref": [f"S{i:08d}" for i in range(90_000_001, 90_000_001 + orph)],
    "settlement_date": pd.to_datetime(rng.choice(pay_days, orph)),
    "client_id": [f"CL{x:05d}" for x in rng.integers(1, 1800, orph)],
    "payment_type": rng.choice(["Wire", "ACH"], orph),
    "currency": "USD",
    "amount": np.round(rng.lognormal(9.2, 1.4, orph), 2),
    "counterparty_bank": "Unknown",
})
settle = pd.concat([settle, orphans], ignore_index=True).sample(frac=1, random_state=SEED)
settle = settle[["settlement_ref", "payment_id", "settlement_date", "client_id",
                 "payment_type", "currency", "amount", "counterparty_bank"]]

ledger.to_csv(OUT / "payments_ledger.csv", index=False)
settle.to_csv(OUT / "settlement_records.csv", index=False)
print(f"payments_ledger.csv     {len(ledger):,} rows")
print(f"settlement_records.csv  {len(settle):,} rows")
print("Planted: missing=180 amount_mismatch=120 late=150 duplicates=90 "
      "currency_mismatch=60 orphans=70")
