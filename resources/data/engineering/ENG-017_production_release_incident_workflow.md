# ENG-017 — Production Release and Incident Management Workflow
Document ID: ENG-017
Department: Engineering
Access: Engineering and admin only

## Release workflow
Confirm peer review and passing automated tests (ENG-006). Ticket must include scope, rollback plan and monitoring. Deploy to approved staging and run smoke tests. Obtain designated release owner/approver approval before production. Monitor service health and record outcome.

## Incident workflow
For sustained errors or critical customer impact, on-call follows documented rollback plan, informs incident lead, records observations, assesses severity, stabilizes service, validates recovery and documents follow-up. Do not bypass approval or modify production data outside approved procedure.

## Test questions
- What is required before production? Peer review, passing tests, scoped ticket with rollback/monitoring, staging smoke tests and required approval.
- What if a release causes sustained errors? Follow rollback plan, inform incident lead, record observations and validate recovery.
- Casually: Can we push if tests pass? No, staging smoke tests and required release approval are still needed.
