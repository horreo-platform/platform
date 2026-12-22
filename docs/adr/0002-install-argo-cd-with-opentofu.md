# 0002. Install Argo CD with OpenTofu

## Status

Accepted

## Date

2026-12-22

## Context

Argo CD cannot install itself from Git before it exists, so something has to bootstrap it. `task up` must also work when it is run a second time. A later, optional deployment to Azure will need infrastructure as code.

## Decision

k3d creates the cluster, and OpenTofu installs only what goes inside it: one Helm release for Argo CD and a second one for the root Application. State stays local, and `task down` deletes it together with the cluster.

## Alternatives considered

- **Scripts calling Helm.** Fewer tools, but ordering, inputs and drift would be our own code, with no plan to review before a change.
- **Creating the cluster from OpenTofu too.** It depends on a community provider for k3d. On Azure, OpenTofu would create the cluster.
- **One release for both.** The `Application` kind does not exist until Argo CD's CRDs are installed, so the root Application goes in a later release.

## Consequences

- The bootstrap is declarative, and the provider is fixed to the `k3d-horreo` context.
- It is one more tool and language for only two releases.
- Local state cannot be shared and has no backup. That is acceptable only because the cluster is disposable.
- Deleting the cluster without `task down` leaves a state file that describes nothing.
- The local `root-app` chart carries a version that we bump when its template changes.
