# 0003. Deploy with Argo CD

## Status

Accepted

## Date

2026-12-22

## Context

The cluster runs on a laptop that GitHub cannot reach. No pipeline should hold Kubernetes credentials, and every change must be traceable to a commit.

## Decision

We will use Argo CD with an app of apps: it pulls from Git and syncs automatically, with `prune` and `selfHeal`. It polls every 60 seconds with no jitter, because a webhook cannot be delivered to the laptop.

## Alternatives considered

- **Flux.** It also pulls from Git and would meet the same constraints. It lost mainly on the interface: Argo CD ships a web UI that shows what is synced and healthy, which helps in a demo, while Flux's documentation points to separate UIs.
- **`kubectl` or `helm` from the pipeline.** It needs network access to the cluster and credentials stored in GitHub.

## Consequences

- Pipelines only write to Git and the registry. Rolling back is reverting a commit.
- Manual changes to managed resources are undone, so debugging with `kubectl edit` does not stick.
- A change is noticed on the next poll, not immediately. Polling more often than the default also means more requests to GitHub.
- Argo CD is several components to run inside a small memory budget, and it holds broad permissions in the cluster.
- Nothing is pushed back to the pipeline: a successful run does not mean the deployment is healthy.
