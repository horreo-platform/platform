# 0001. Run the cluster with k3d

## Status

Accepted

## Date

2026-12-22

## Context

The platform runs on one Windows laptop with 16 GB of RAM and Docker Desktop, and the cluster has a budget of 6 GB or less. It must be created and deleted with one command, from a file kept in Git.

## Decision

We will run k3s inside Docker with k3d, configured in `cluster/k3d.yaml`, with one server and no agents. `task up` passes the k3s image pinned in `versions.yaml`.

## Alternatives considered

- **kind.** Its primary design goal is testing Kubernetes itself. It would work, but we would have to install and maintain an ingress controller that k3s already ships.
- **minikube.** It supports several drivers, virtual machines and Docker among them. That flexibility solves a problem we do not have, since Docker Desktop is already there.

## Consequences

- One small configuration file describes the cluster, and Traefik is there from the start.
- We expect k3s to fit the memory budget better than a fuller setup, but we have not measured or compared any of the three tools.
- k3s is a distribution with its own bundled components and defaults. What works here may need changes on a managed cluster.
- k3d is a community project, not an official SUSE/Rancher product.
- A single node shows nothing about scheduling across nodes or high availability.
