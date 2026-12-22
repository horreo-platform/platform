terraform {
  required_version = "= 1.13.12"

  required_providers {
    helm = {
      source  = "hashicorp/helm"
      version = "= 3.3.0"
    }
  }
}
