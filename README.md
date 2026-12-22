# Horreo

Horreo is an internal developer platform that runs on a local Kubernetes cluster (k3d). The goal is that a
developer can create a service from a form and get a repository, CI/CD, a deployment and observability without
writing Kubernetes manifests.

## Status

Phase 2 (the full path of a service). A merge in a service repository is tested, scanned, published and deployed to
`dev`. Promoting to `prod` is a pull request. CI checks the platform on a temporary cluster for every pull request.
Monitoring and the form that creates services do not exist yet.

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
task test     # checks that need no cluster
task up       # creates the cluster and waits until everything is healthy
task urls     # shows where everything is
task down     # deletes the cluster and everything in it
```

## How it fits together

```text
task up
├── k3d       creates the cluster                      cluster/k3d.yaml
└── OpenTofu  installs Argo CD and the root app        infra/
    └── Argo CD  finds the registered services         services/
        └── deploys each one with the common chart     charts/service/
```

A service is a repository of its own, such as [payments-api](https://github.com/horreo-platform/payments-api), created
from [template-node-api](https://github.com/horreo-platform/template-node-api):

```text
merge in main
└── service-ci.yml       test, build, scan, publish, write the digest to values-dev.yaml
    └── Argo CD          deploys dev
        └── Promote      opens a pull request that copies the digest to values-prod.yaml
            └── Argo CD  deploys prod
```

After that, changes reach the cluster through Git: Argo CD checks this repository every 60 seconds. The reasons
behind each choice are in [docs/adr](docs/adr).

`task` on its own lists all tasks.
