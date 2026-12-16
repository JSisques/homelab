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

# Every */lxc.yaml and */vm.yaml in the repository passes the inventory rules
# (ADR-0025, ADR-0092).
run "repository_inventories" {
  command = plan

  # vm.tf wires storage/vm.yaml to the VM base module: the root plan creates
  # the pbs VM with the size of ADR-0092.
  assert {
    condition     = keys(module.vm) == ["pbs"]
    error_message = "The root plan must create one VM per entry of every vm.yaml: only pbs."
  }

  assert {
    condition = module.vm["pbs"].planned == {
      vm_id        = 211
      name         = "pbs"
      cores        = 2
      memory       = 4096
      floating     = 0
      disk_size    = 32
      datastore_id = "local-lvm"
    }
    error_message = "The root plan must create the pbs VM as VMID 211, with 2 cores, 4096 MiB without ballooning and a 32 GB disk on local-lvm (ADR-0092)."
  }
}

# The tailnet policy is the file in Git (ADR-0082), and the split DNS resolves
# homelab.jsisques.net with the two AdGuard replicas (ADR-0056, ADR-0060).
run "tailscale" {
  command = plan

  assert {
    condition     = tailscale_acl.policy.acl == file("network/tailscale/policy.json")
    error_message = "The tailscale_acl must read the policy file network/tailscale/policy.json."
  }

  assert {
    condition     = tailscale_dns_split_nameservers.homelab.domain == "homelab.jsisques.net"
    error_message = "The split DNS must resolve homelab.jsisques.net (ADR-0056, ADR-0060)."
  }

  assert {
    condition     = toset(tailscale_dns_split_nameservers.homelab.nameservers) == toset(["192.168.0.203", "192.168.0.204"])
    error_message = "The split DNS must use exactly the two AdGuard replicas as nameservers (ADR-0056, ADR-0060)."
  }
}