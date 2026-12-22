# 0005. Expose services with Traefik

## Status

Accepted

## Date

2026-12-22

## Context

Argo CD and every service need an HTTP address on the laptop, one host name each, such as `hello.dev.localhost:8080`. k3s deploys Traefik by default.

## Decision

We will use the Traefik that ships with k3s. Port 8080 on `127.0.0.1` maps to port 80 of the k3d load balancer, and applications declare standard `Ingress` resources with class `traefik`.

## Alternatives considered

- **Another ingress controller.** We would disable Traefik, then install, pin and upgrade a replacement. Nothing we need today justifies that work.
- **`kubectl port-forward` or one port per service.** No host names, and a manual step for each new service.

## Consequences

- No extra component to install.
- Traefik's version moves with k3s: we do not choose it separately in `versions.yaml`. Changing its settings goes through k3s's `HelmChartConfig`, not by editing its manifest.
- The network policy in the service chart names Traefik's namespace and label, so replacing the controller means changing the chart as well as the Ingress class.
- Traffic is plain HTTP, which is why Argo CD runs in insecure mode. This is acceptable only because the port listens on the local machine.
- Another cluster, such as one on Azure, may not include Traefik.
