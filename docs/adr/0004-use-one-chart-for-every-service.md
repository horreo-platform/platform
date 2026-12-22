# 0004. Use one chart for every service

## Status

Accepted

## Date

2026-12-22

## Context

Every service needs the same resources with the same rules: probes, requests and limits, a non-root read-only container, a network policy and common labels. When each project copies its manifests, each copy ages on its own.

## Decision

We will keep one Helm chart, `charts/service`, in the platform repository. A service supplies only values, which `values.schema.json` validates.

## Alternatives considered

- **One chart per service.** Each team gets full freedom, but a fix has to be repeated in every repository and the rules drift.
- **A library chart wrapped by a chart per service.** Services could add their own resources, but each would have to pick up new versions, which is the upkeep we want to remove.

## Consequences

- A fix or a new default reaches every service at once, and services stay small.
- So does a bug. Services follow the platform revision, with no per-service version pin, so a bad change can break `dev` and `prod` together. Tests on the rendered output and review reduce this risk but do not remove it.
- The chart fixes the contract: port 8080, `/healthz` and `/readyz`, a single container.
- A service that needs something else, such as a volume or a worker without HTTP, has to wait for the chart to support it. Each such option makes the chart harder to read and test.
