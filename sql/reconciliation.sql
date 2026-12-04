-- =====================================================================
-- Payments Ledger vs Settlement Reconciliation
-- Portable SQL (Snowflake / DuckDB). Tables: payments_ledger, settlement_records
-- The Alteryx workflow in ALTERYX_WORKFLOW_GUIDE.md implements the same logic.
-- =====================================================================

-- 1) Duplicates in the settlement feed
CREATE OR REPLACE VIEW recon_duplicates AS
SELECT payment_id, COUNT(*) AS occurrences
FROM settlement_records
GROUP BY payment_id
HAVING COUNT(*) > 1;

-- 2) De-duplicated settlement feed (keep first row per payment)
CREATE OR REPLACE VIEW settlement_dedup AS
SELECT * FROM (
    SELECT s.*, ROW_NUMBER() OVER (PARTITION BY payment_id ORDER BY settlement_ref) AS rn
    FROM settlement_records s
) WHERE rn = 1;

-- 3) Full outer join and exception classification
CREATE OR REPLACE VIEW recon_exceptions AS
WITH j AS (
    SELECT COALESCE(l.payment_id, s.payment_id) AS payment_id,
           l.value_date, s.settlement_date,
           l.client_id, l.payment_type, l.counterparty_bank,
           l.currency AS ledger_currency, s.currency AS settle_currency,
           l.amount   AS ledger_amount,   s.amount   AS settle_amount,
           l.payment_id IS NOT NULL AS in_ledger,
           s.payment_id IS NOT NULL AS in_settlement
    FROM payments_ledger l
    FULL OUTER JOIN settlement_dedup s ON l.payment_id = s.payment_id
)
SELECT *,
       CASE
         WHEN NOT in_settlement                       THEN 'Missing in settlement'
         WHEN NOT in_ledger                           THEN 'Orphan settlement (not in ledger)'
         WHEN ledger_currency <> settle_currency      THEN 'Currency mismatch'
         WHEN ABS(ledger_amount - settle_amount) > 0.01 THEN 'Amount mismatch'
         WHEN settlement_date > value_date + INTERVAL '1 day' THEN 'Late settlement'
       END AS exception_type,
       ROUND(COALESCE(settle_amount, 0) - COALESCE(ledger_amount, 0), 2) AS amount_difference,
       CASE WHEN in_ledger AND in_settlement THEN
            CAST(settlement_date AS DATE) - CAST(value_date AS DATE) END AS days_late
FROM j;

-- 4) Exceptions only, with a materiality-based priority
CREATE OR REPLACE VIEW recon_exception_report AS
SELECT payment_id, exception_type, client_id, payment_type, counterparty_bank,
       value_date, settlement_date, ledger_currency, settle_currency,
       ledger_amount, settle_amount, amount_difference, days_late,
       CASE WHEN GREATEST(COALESCE(ledger_amount,0), COALESCE(settle_amount,0)) >= 50000 THEN 'P1'
            WHEN GREATEST(COALESCE(ledger_amount,0), COALESCE(settle_amount,0)) >= 10000 THEN 'P2'
            ELSE 'P3' END AS priority
FROM recon_exceptions
WHERE exception_type IS NOT NULL;

-- 5) Data-quality scorecard
CREATE OR REPLACE VIEW recon_dq_scorecard AS
SELECT 'Ledger records'                  AS metric, COUNT(*) AS value FROM payments_ledger
UNION ALL SELECT 'Settlement records (raw)',          COUNT(*) FROM settlement_records
UNION ALL SELECT 'Duplicate settlement rows',         COALESCE(SUM(occurrences - 1), 0) FROM recon_duplicates
UNION ALL SELECT 'Matched cleanly',                   COUNT(*) FROM recon_exceptions WHERE in_ledger AND in_settlement AND exception_type IS NULL
UNION ALL SELECT 'Missing in settlement',             COUNT(*) FROM recon_exceptions WHERE exception_type = 'Missing in settlement'
UNION ALL SELECT 'Orphan settlement (not in ledger)', COUNT(*) FROM recon_exceptions WHERE exception_type = 'Orphan settlement (not in ledger)'
UNION ALL SELECT 'Amount mismatch',                   COUNT(*) FROM recon_exceptions WHERE exception_type = 'Amount mismatch'
UNION ALL SELECT 'Currency mismatch',                 COUNT(*) FROM recon_exceptions WHERE exception_type = 'Currency mismatch'
UNION ALL SELECT 'Late settlement',                   COUNT(*) FROM recon_exceptions WHERE exception_type = 'Late settlement';
