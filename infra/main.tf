locals {
  argocd = yamldecode(file("${path.module}/../versions.yaml")).charts["argo-cd"]
}

# The context is fixed so that this can never change another cluster.
provider "helm" {
  kubernetes = {
    config_path    = "~/.kube/config"
    config_context = "k3d-horreo"
  }
}

resource "helm_release" "argocd" {
  name             = "argocd"
  namespace        = "argocd"
  create_namespace = true
  repository       = local.argocd.repo
  chart            = "argo-cd"
  version          = local.argocd.version
  values           = [file("${path.module}/argocd-values.yaml")]
  timeout          = 600
}

# A separate release: the Application kind does not exist until Argo CD is installed.
resource "helm_release" "root_app" {
  name      = "root-app"
  namespace = helm_release.argocd.namespace
  chart     = "${path.module}/root-app"
  values = [yamlencode({
    repoURL    = var.repo_url
    revision   = var.revision
    monitoring = var.monitoring
  })]
}
