# Tests of the repository's root module, run from the repository root with
# `tofu test -test-directory=platform/lxc/tests`. The providers are mocked:
# no test reaches Proxmox or Tailscale.
#
# Separate from lxc.tftest.hcl, whose runs plan the LXC base module: OpenTofu
# resolves a mock the module under test does not declare as hashicorp/<name>
# in that module's scope (opentofu/opentofu#2603), so the tailscale mock of
# the root module's tailscale.tf cannot share a file with those runs.

mock_provider "proxmox" {}
mock_provider "tailscale" {}

# Every */lxc.yaml in the repository passes the inventory rules (ADR-0025).
run "repository_inventories" {
  command = plan
}