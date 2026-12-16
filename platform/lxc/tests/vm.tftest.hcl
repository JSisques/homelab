# Tests of the VM base module (ADR-0092), run from the repository root with
# `tofu test -test-directory=platform/lxc/tests`. The provider is mocked: no
# test reaches Proxmox.

mock_provider "proxmox" {}

run "vm" {
  command = plan

  module {
    source = "./platform/vm"
  }

  variables {
    name   = "pbs"
    domain = "storage"
    vmid   = 211
    cores  = 2
    memory = 4096
    disk   = 32
  }

  assert {
    condition     = proxmox_virtual_environment_vm.this.vm_id == 211 && proxmox_virtual_environment_vm.this.name == "pbs"
    error_message = "The VM must get VMID 211 and its name."
  }

  assert {
    condition     = proxmox_virtual_environment_vm.this.cpu[0].cores == 2
    error_message = "The VM must get its cores."
  }

  assert {
    condition     = proxmox_virtual_environment_vm.this.memory[0].dedicated == 4096 && proxmox_virtual_environment_vm.this.memory[0].floating == 0
    error_message = "The VM must get its memory, without ballooning (ADR-0092)."
  }

  assert {
    condition = (
      length(proxmox_virtual_environment_vm.this.disk) == 1 &&
      proxmox_virtual_environment_vm.this.disk[0].interface == "scsi0" &&
      proxmox_virtual_environment_vm.this.disk[0].size == 32 &&
      proxmox_virtual_environment_vm.this.disk[0].datastore_id == "local-lvm"
    )
    error_message = "The VM must get one system disk of its size on local-lvm (ADR-0092)."
  }

  assert {
    condition     = proxmox_virtual_environment_vm.this.network_device[0].bridge == "vmbr0"
    error_message = "The VM must be on vmbr0, as every LXC."
  }

  assert {
    condition     = proxmox_virtual_environment_vm.this.tags == tolist(["storage", "vm"])
    error_message = "The VM must be tagged with its type and its domain."
  }

  assert {
    condition     = proxmox_virtual_environment_vm.this.started == true && proxmox_virtual_environment_vm.this.on_boot == true
    error_message = "The VM must be started when created, and at every host boot, as every LXC."
  }
}
