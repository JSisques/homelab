# The API token comes from PROXMOX_VE_API_TOKEN in the .env. Its user and
# least-privilege role are created as docs/domains/platform.md describes.
provider "proxmox" {
  # The host address is static, set by the answer.toml (ADR-0022).
  endpoint = "https://192.168.0.200:8006/"

  # The host serves its self-signed certificate. Internal TLS is still an open
  # question (docs/open-questions.md); the API is reachable only from the LAN.
  insecure = true
}
