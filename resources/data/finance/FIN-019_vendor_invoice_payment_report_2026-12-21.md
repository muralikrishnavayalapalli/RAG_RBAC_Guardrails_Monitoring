# FIN-019 — Vendor Invoice and Payment Status Report
Report date: 2026-12-21
Document ID: FIN-019
Department: Finance
Access: Finance and admin only

## Executive summary
Invoices received: 145 | Processed: 118 | Pending approval: 17 | Pending validation: 6 | Unclassified intake: 4
Reconciliation: 118 + 17 + 6 + 4 = 145. Pending processing/approval: 23 (17+6); four unclassified intake records need triage.
Pending invoice value for approval/validation: ₹18,75,000.
Payments completed: 96 | Awaiting release: 8 | Scheduled: 4 | Payment records: 108.
"Scheduled" = approved and assigned a future payment-run date. "Awaiting release" = approved but still requires release authorization. Neither is completed.
Payment cycle is separate from monthly invoice intake. Awaiting-release backlog: 8 payments, ₹6,20,000. Scheduled: 4 payments, ₹3,10,000.

## Details
Fictional aggregate report. Invoice statuses reconcile to 145. Payment statuses reconcile to 108 payment records (96+8+4). Scheduled and awaiting-release amounts are separate; don't add them to completed payments.

## Test questions
- How do 145 received invoices reconcile? 118 processed, 17 awaiting approval, six validation pending, four unclassified intake.
- What is scheduled vs awaiting release? Scheduled has a future run date; awaiting release still needs authorization.
- Casually: What's stuck with invoices and payments? 17 approval, six validation, four unclassified; eight payments worth ₹6,20,000 await release; four worth ₹3,10,000 are scheduled.
