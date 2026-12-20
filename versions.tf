# The one root module of the homelab, with one state (ADR-0026, ADR-0036).
terraform {
  # use_lockfile needs S3 conditional writes, available since OpenTofu 1.10 (ADR-0018).
  required_version = ">= 1.10.0"

  required_providers {
    proxmox = {
      source = "bpg/proxmox"
      # Exact pin: a 0.x minor version of this provider can break (ADR-0028).
      version = "= 0.124.0"
    }

    tailscale = {
      source = "tailscale/tailscale"
      # Exact pin, like bpg/proxmox above (ADR-0028): the policy file and the
      # split DNS of the tailnet change with every bump (ADR-0082).
      version = "= 0.30.0"
    }
  }

  # Created by hand, once, as docs/architecture/deployment.md describes (ADR-0026).
  backend "s3" {
    bucket       = "jsisques-homelab-tofu-state"
    key          = "homelab.tfstate"
    region       = "eu-south-2"
    use_lockfile = true
  }

  # Client-side encryption: the state and saved plans leave the house encrypted
  # (ADR-0007). The key provider, with the passphrase, comes from TF_ENCRYPTION
  # in the .env, so no secret is written here.
  encryption {
    method "aes_gcm" "state" {
      keys = key_provider.pbkdf2.state
    }

    # enforced: refuse to write an unencrypted state or plan.
    state {
      method   = method.aes_gcm.state
      enforced = true
    }

    plan {
      method   = method.aes_gcm.state
      enforced = true
    }
  }
}
