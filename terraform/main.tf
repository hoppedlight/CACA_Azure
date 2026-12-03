terraform {
  required_providers {
    render = {
      source  = "render-oss/render"
      version = "1.9.1"
    }
  }
}

provider "render" {
  api_key  = var.render_api_key
  owner_id = var.render_owner_id
}

# Input variables (actual values live in terraform.tfvars)
variable "render_api_key" {
  description = "Render API Key"
  type        = string
  sensitive   = true
}

variable "render_owner_id" {
  description = "Render Workspace Owner ID (tea-...)"
  type        = string
}

resource "render_postgres" "db" {
  name    = "eventbooking-pgdb"
  plan    = "free"
  version = "18"
  region  = "frankfurt"
}

resource "render_web_service" "web" {
  name   = "CACA_Azure"
  plan   = "free"
  region = "frankfurt"
  runtime_source {
    image {
      image_url = "ghcr.io/hoppedlight/caca_azure"
      tag       = "latest"
    }
  }

  env_vars = {
    DATABASE_URL = {
      value = replace(
        render_postgres.db.connection_info.internal_connection_string,
        "/^postgres(ql)?:/",
        "postgresql+psycopg2:"
      )
    }
    PORT = {
      value = "5000"
    }
    APP_VERSION = {
      value = "1.0"
    }
  }
}

output "web_service_url" {
  description = "Public URL of the deployed EventBooking app"
  value       = render_web_service.web.url
}