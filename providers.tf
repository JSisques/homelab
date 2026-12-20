# The API token comes from PROXMOX_VE_API_TOKEN in the .env. Its user and
# least-privilege role are created as docs/architecture/deployment.md describes.
provider "proxmox" {
  # The host address is static, set by the answer.toml (ADR-0022).
  endpoint = "https://192.168.0.200:8006/"

  # The host serves its self-signed certificate. Certificates for service names
  # come with the network domain (ADR-0056); the API is reachable only from
  # the LAN.
  insecure = true
}

# The Tailscale OAuth client comes from TAILSCALE_OAUTH_CLIENT_ID and
# TAILSCALE_OAUTH_CLIENT_SECRET in the .env, read by tofu like
# PROXMOX_VE_API_TOKEN above. The owner creates the client once, with the
# policy_file and dns scopes (docs/operations/network.md#tailscale). The tailnet
# is the one the client belongs to.
provider "tailscale" {}
