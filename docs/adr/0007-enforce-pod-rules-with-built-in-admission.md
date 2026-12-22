# 0007. Enforce pod rules with built-in admission

## Status

Accepted

## Date

2026-12-22

## Context

The common chart already produces safe pods, but nothing stops a manifest that does not use it. The cluster must reject images from elsewhere, containers without limits and containers that run as root. Memory is scarce.

## Decision

We will use two features that are part of Kubernetes. The `restricted` Pod Security level, set as a label on each service namespace, covers root, privileged containers and host access. One `ValidatingAdmissionPolicy` adds what that level does not check: registry and digest, CPU and memory limits, and a read-only root filesystem.

## Alternatives considered

- **Kyverno.** It can also change resources, generate them and verify signatures. We need none of that yet, and it runs extra pods.
- **Only a `ValidatingAdmissionPolicy`.** It would repeat, as our own expressions, rules that Kubernetes already maintains.
- **Checks only in CI.** They can be skipped, because the cluster would still accept anything.

## Consequences

- No extra pods, and no webhook that can be down.
- The rules check Pods, not Deployments. A bad Deployment is accepted and then never gets its pods: the reason is in the ReplicaSet events.
- They apply to namespaces with the `service` label, which the ApplicationSet sets. Platform namespaces are not covered.
- The registry rule trusts everything published in the organization. It does not prove which pipeline built an image; signatures would.
