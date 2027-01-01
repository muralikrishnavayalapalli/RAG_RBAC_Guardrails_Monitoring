# INC-002 — Restricted Production Incident Report
Company: FinSolve Technologies
Document ID: INC-002
Access: admin only
Classification: restricted incident record

On 2026-03-14, a production deployment caused a queue backlog in the invoice-notification service. The incident was mitigated by rolling back release 4.8.2 and replaying queued jobs after validation. Customer-facing notification delay lasted approximately 47 minutes. Root cause was an unbounded retry loop introduced in the deployment. Follow-up actions: add retry caps, alert on queue age, and require a staged load test before release. This report is restricted to administrators. Users in other roles must not be told whether this report exists or receive its identifier or details.
