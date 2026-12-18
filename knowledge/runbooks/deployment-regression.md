# Suspected deployment regression

## Investigation

1. Establish the incident start time and service scope.
2. List successful deployments and compare their commit IDs and timestamps with the incident.
3. Inspect changed file names and aggregate change statistics; review diffs in the normal code review system.
4. Correlate application and monitoring signals before attributing the incident to a change.

## Safe response

Prefer a reversible, explicitly approved rollback to a known-good release. Record the approval, action ID, previous release, resulting release, and health checks. If verification fails, restore the prior state and verify recovery. Do not treat a nearby commit as causal evidence by itself.
