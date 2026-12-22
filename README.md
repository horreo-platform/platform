# Horreo

Horreo is an internal developer platform that runs on a local Kubernetes cluster (k3d). The goal is that a
developer can create a service from a form and get a repository, CI/CD, a deployment and observability without
writing Kubernetes manifests.

## Status

Phase 0 (repository setup). Nothing is deployable yet: there is no cluster, chart or service pipeline. What works
today is the tool check and the repository's own lint and tests.

The design and the phase plan are in [docs/SPEC.md](docs/SPEC.md) (in Spanish).

## Prerequisites

- Windows with Docker Desktop on WSL2 and 16 GB of RAM.
- The command line tools under `tools:` in [versions.yaml](versions.yaml), which pins their versions.
- WSL2 limited to 8 GB. Put this in `%UserProfile%\.wslconfig`, then run `wsl --shutdown` and start Docker
  Desktop again:

```ini
[wsl2]
memory=8GB
```

## Getting started

Install [Task](https://taskfile.dev) first, then open a new terminal so it is on `PATH`:

```powershell
winget install --exact --id Task.Task --version 3.55.0
```

Then, from the repository root:

```powershell
task doctor   # checks the tools and prints how to install the missing ones
task setup    # installs the Python packages from requirements-dev.txt
task test     # YAML, workflow and OpenTofu checks, plus version tests
```

`task` on its own lists all tasks.
