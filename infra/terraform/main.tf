terraform {
  required_version = ">= 1.6.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.45"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

variable "project_id" { type = string }
variable "region" { type = string }
variable "gke_cluster_name" { type = string }

resource "google_container_cluster" "vallora" {
  name     = var.gke_cluster_name
  location = var.region
  deletion_protection = false

  initial_node_count = 1
}
