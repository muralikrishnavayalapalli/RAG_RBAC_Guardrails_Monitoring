# ENG-006 — Service Release Runbook
Document ID: ENG-006
Department: Engineering
Audience: Engineering and IT operations

## Standard release checklist
1. Confirm the change has peer review and passing automated tests.
2. Verify the release ticket identifies owner, scope, rollback plan, and monitoring checks.
3. Deploy to the approved staging environment and run smoke tests.
4. Obtain the required release approval before production deployment.
5. Monitor service health and error rates after deployment; record the outcome in the ticket.

## Rollback
If a release causes sustained errors or critical customer impact, the on-call engineer follows the documented rollback plan, informs the incident lead, and records timestamps and observations. Do not bypass approval or modify production data outside the approved procedure.

## Frequently asked questions
- **Where do I report a failed build?** Open an engineering ticket with the build link, failure summary, and relevant logs.
- **Who approves production releases?** The designated release owner and approver listed in the change ticket.
- **Can I share credentials in a ticket?** No. Use the approved secrets-management workflow and never paste credentials into logs or tickets.