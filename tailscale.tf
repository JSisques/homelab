# The tailnet policy and the split DNS of the Tailscale subnet router, from
# Git and never from the admin console (ADR-0082). The tailscale_acl resource
# owns the whole policy file: a change made in the console is reverted by the
# next deploy. The provider authenticates with the OAuth client of
# TAILSCALE_OAUTH_CLIENT_ID and TAILSCALE_OAUTH_CLIENT_SECRET in the .env.

resource "tailscale_acl" "policy" {
  # Only the owner reaches 192.168.0.0/24, the LAN, on every port: the same
  # access as the admin WireGuard VPN (ADR-0010). The subnet router
  # advertises 192.168.0.0/23, so home devices keep the LAN's /24 (#300).
  # The tag and the route approval are in the file (ADR-0082).
  acl = file("${path.module}/network/tailscale/policy.json")
}

# homelab.jsisques.net is resolved by the two AdGuard Home replicas,
# 192.168.0.203 and 192.168.0.204 (ADR-0056, ADR-0060), so tailnet clients
# resolve the homelab names like the LAN does.
resource "tailscale_dns_split_nameservers" "homelab" {
  domain      = "homelab.jsisques.net"
  nameservers = ["192.168.0.203", "192.168.0.204"]
}