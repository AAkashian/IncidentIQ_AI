# Payment latency and dependency timeouts

## Symptoms

- P95/P99 request latency rises, or the payment endpoint returns timeouts.
- A downstream dependency may be slow while the local application process remains healthy.

## Investigation

1. Correlate request and correlation IDs across the JSON logs.
2. Compare request latency, 5xx rate, and dependency timeout events over the same incident window.
3. Check whether a recent successful deployment overlaps the start of the incident.
4. Separate a current health snapshot from evidence recorded at incident time.

## Safe response

Use bounded timeouts and retries only for idempotent operations. Avoid retrying payment writes without an idempotency key. Roll back a release only after confirming the deployment is relevant and a reviewer approves the change. Compare health and latency after the approved change.

## Evidence

This is a general runbook. Historical correlation does not establish causation.
