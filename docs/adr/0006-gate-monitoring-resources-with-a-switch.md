# 0006. Gate monitoring resources with a switch

## Status

Accepted

## Date

2026-12-22

## Context

The service chart creates a `ServiceMonitor`, a kind defined by a Prometheus Operator CRD. The minimal profile has no monitoring stack, and Argo CD fails to sync a kind that the cluster does not know.

## Decision

One boolean, `monitoring`, is set in OpenTofu and passed to the root Application, then to the `gitops` chart, then to the service chart. It controls the `ServiceMonitor` and the network policy rule that admits Prometheus. It is off by default.

## Alternatives considered

- **Always install only the CRDs.** The community `prometheus-operator-crds` chart can do it, and the switch would disappear. But the minimal profile would carry objects that nothing reads, plus one more version to keep in step.
- **Helm's `.Capabilities.APIVersions`.** Argo CD passes the target cluster's API versions by default, so it would work. But Git would no longer say whether monitoring is on, the output would depend on the cluster at render time, and a missing CRD would silently drop monitoring instead of failing.

## Consequences

- What gets rendered is explicit and can be tested in both states without a cluster.
- The value has to be passed through every layer, and a new Application can forget it.
- The switch can disagree with reality: on without the CRDs breaks the sync, off with the stack installed leaves services unmonitored.
- Only the minimal profile works until the monitoring stack arrives in phase 3.
