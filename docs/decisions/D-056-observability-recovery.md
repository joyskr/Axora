# D-056 — Progressive hybrid observability and disaster recovery

**Status:** Approved (Option C)  
**Approval:** Project owner, 2026-12-29  
**Phase:** 1 — System Architecture  
**Baseline:** [PRD v1.0](../../PRD.md), §§29–31, 37 · [Architecture v1.0](../../ARCHITECTURE.md)

## Decision
Lightweight structured logs initially; OpenTelemetry-compatible metrics/traces, GPU and finance monitoring, alerts, recovery procedures and encrypted backups. Prometheus/Grafana/Loki, Sentry or equivalent, DCGM/NVML, Alertmanager candidates.

## Alternatives and rationale
Fully managed stack costs and lock-in; full self-hosted monitoring increases operations too early.

## Consequences and implementation boundaries
Correlation IDs without sensitive data; proposed production targets 99.9% availability, RPO 15m and RTO 4h are goals, not achieved guarantees. Restore tests and exact thresholds later.

Approval establishes architecture direction, not implemented or operational capability.
