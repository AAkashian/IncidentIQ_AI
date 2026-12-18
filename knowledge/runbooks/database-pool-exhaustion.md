# Database connection pool exhaustion

## Symptoms

- Requests fail with a SQLAlchemy pool timeout while PostgreSQL still responds to direct health checks.
- Checked-out connections approach `pool_size + max_overflow`.
- Long-running or idle-in-transaction sessions may hold scarce connections.

## Investigation

1. Compare the application pool snapshot with PostgreSQL's active, idle, and idle-in-transaction connection counts.
2. Inspect redacted active slow queries and correlate timestamps with application errors.
3. Check for connection leaks and sessions that are not closed in `finally` blocks.
4. Review recent deployed changes before changing pool limits.

## Safe response

Confirm the application and database limits together before increasing pool capacity. Fix leaked sessions or unexpectedly long transactions first. A larger application pool can overload PostgreSQL when multiplied across workers. Verify with a bounded load test and compare timeout counts before and after.

## Evidence

This is a general runbook. Treat it as guidance, not proof of the current incident's cause.
