# Tests of the root module and the LXC base module, run from the repository
# root with `tofu test -test-directory=platform/lxc/tests`. The provider is
# mocked: no test reaches Proxmox.

mock_provider "proxmox" {}

# The root module: every */lxc.yaml in the repository passes the inventory
# rules (ADR-0025).
run "repository_inventories" {
  command = plan
}

run "container" {
  command = plan

  module {
    source = "./platform/lxc"
  }

  variables {
    name   = "web"
    domain = "web"
    vmid   = 205
    ip     = "192.168.0.205"
    cores  = 2
    memory = 1024
    disk   = 32
  }

  assert {
    condition     = proxmox_virtual_environment_container.this.vm_id == 205
    error_message = "The container must get VMID 205."
  }

  assert {
    condition     = proxmox_virtual_environment_container.this.initialization[0].ip_config[0].ipv4[0].address == "192.168.0.205/24"
    error_message = "The container must get its address in 192.168.0.0/24."
  }

  assert {
    condition     = proxmox_virtual_environment_container.this.cpu[0].cores == 2 && proxmox_virtual_environment_container.this.memory[0].dedicated == 1024
    error_message = "The container must get its CPU and memory."
  }

  assert {
    condition     = proxmox_virtual_environment_container.this.disk[0].size == 32 && proxmox_virtual_environment_container.this.disk[0].datastore_id == "local-lvm"
    error_message = "The container must get its disk size on local-lvm."
  }

  assert {
    condition     = proxmox_virtual_environment_container.this.operating_system[0].template_file_id == "local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst"
    error_message = "The container must be created from the Debian 13 template."
  }

  assert {
    condition     = proxmox_virtual_environment_container.this.features[0].nesting == true
    error_message = "The container must allow nesting, which Docker needs."
  }

  assert {
    condition     = proxmox_virtual_environment_container.this.tags == tolist(["lxc", "web"])
    error_message = "The container must be tagged with its type and its domain."
  }
}
