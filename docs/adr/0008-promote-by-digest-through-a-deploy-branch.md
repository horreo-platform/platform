# 0008. Promote by digest through a deploy branch

## Status

Accepted

## Date

2026-12-22

## Context

Prod must run exactly what was tested in dev. The pipeline has to record which version runs where without access to the cluster or to other repositories, and a rollback must be simple.

## Decision

Each service has a `deploy` branch that contains only `values-dev.yaml` and `values-prod.yaml`. The pipeline writes the image digest to the first one. **Promote** opens a pull request that copies it to the second one. Nothing is rebuilt.

## Alternatives considered

- **Tags instead of digests.** Easier to read, but a tag can be moved to another image after it was tested.
- **Values in `main`.** Every deployment would add an automatic commit to the code history and could start the pipeline again.
- **Values in the platform repository.** Every service would need a credential to write there, instead of its own `GITHUB_TOKEN`.

## Consequences

- Rolling back is reverting a commit in `deploy`, and that history shows what ran and when.
- A digest says nothing to a person. The commit message carries the short SHA of the code.
- Reverting only changes the image and values. A change in the common chart is rolled back in the platform repository.
- Runs on `main` wait for each other, so an older commit cannot deploy over a newer one.
- GitHub Actions needs the organization's permission to open pull requests.
