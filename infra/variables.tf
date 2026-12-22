variable "repo_url" {
  description = "Git repository that Argo CD reads"
  type        = string
  default     = "https://github.com/horreo-platform/platform.git"
}

variable "revision" {
  description = "Branch, tag or commit that Argo CD follows"
  type        = string
  default     = "main"
}

variable "monitoring" {
  description = "Create the resources that need the Prometheus Operator"
  type        = bool
  default     = false
}
