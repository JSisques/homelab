# The VM base module: one empty VM, from its definition in <domain>/vm.yaml
# (ADR-0092). What it runs is installed from an ISO and configured by
# Ansible, not here. Its address is checked with the inventories, but set by
# the installer: a VM has no cloud-init here.

terraform {
  required_providers {
    proxmox = {
      source = "bpg/proxmox"
    }
  }
}

variable "name" {
  description = "Name of the VM: its key in vm.yaml."
  type        = string
}

variable "domain" {
  description = "Domain of the VM: the folder of its vm.yaml."
  type        = string
}

variable "vmid" {
  description = "Proxmox VMID, equal to the last octet of the address (ADR-0022)."
  type        = number
}

variable "cores" {
  description = "CPU cores."
  type        = number
}

variable "memory" {
  description = "Memory, in MiB, all of it taken by the VM: no ballooning."
  type        = number
}

variable "disk" {
  description = "System disk size, in GB."
  type        = number
}

resource "proxmox_virtual_environment_vm" "this" {
  node_name   = "pve"
  vm_id       = var.vmid
  name        = var.name
  description = "Managed by OpenTofu from the homelab repository."
  started     = true
  on_boot     = true

  # Without the guest agent, Proxmox cannot ask the VM to shut down, so a
  # destroy stops it. The deploy agent refuses a plan that destroys it anyway
  # (ADR-0024).
  stop_on_destroy = true

  # Sorted as Proxmox stores them, or every plan would show a change.
  tags = sort(["vm", var.domain])

  operating_system {
    type = "l26"
  }

  # The default CPU type of a new VM in Proxmox VE.
  cpu {
    cores = var.cores
    type  = "x86-64-v2-AES"
  }

  # floating = 0 removes the balloon device: the VM keeps all its memory
  # (ADR-0092).
  memory {
    dedicated = var.memory
    floating  = 0
  }

  scsi_hardware = "virtio-scsi-single"

  # A larger size grows the disk in place. A smaller one is also planned in
  # place, but Proxmox cannot shrink a disk, so the deploy agent refuses that
  # plan (ADR-0051).
  disk {
    datastore_id = "local-lvm"
    interface    = "scsi0"
    size         = var.disk
    file_format  = "raw"
    iothread     = true
    discard      = "on"
  }

  network_device {
    bridge = "vmbr0"
    model  = "virtio"
  }
}

# Read by the root module's tests, which cannot see a resource inside a
# module: what the plan gives the VM, from the resource itself.
output "planned" {
  description = "The VMID, name, cores, memory, ballooning floor and system disk the plan gives the VM."
  value = {
    vm_id        = proxmox_virtual_environment_vm.this.vm_id
    name         = proxmox_virtual_environment_vm.this.name
    cores        = proxmox_virtual_environment_vm.this.cpu[0].cores
    memory       = proxmox_virtual_environment_vm.this.memory[0].dedicated
    floating     = proxmox_virtual_environment_vm.this.memory[0].floating
    disk_size    = proxmox_virtual_environment_vm.this.disk[0].size
    datastore_id = proxmox_virtual_environment_vm.this.disk[0].datastore_id
  }
}
