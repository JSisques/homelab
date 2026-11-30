# The LXC base module: one empty Debian 13 container (ADR-0028), from its
# definition in <domain>/lxc.yaml (ADR-0025). What runs inside it is
# configured by Ansible, not here.

terraform {
  required_providers {
    proxmox = {
      source = "bpg/proxmox"
    }
  }
}

variable "name" {
  description = "Host name of the LXC: its key in lxc.yaml."
  type        = string
}

variable "domain" {
  description = "Domain of the LXC: the folder of its lxc.yaml."
  type        = string
}

variable "vmid" {
  description = "Proxmox VMID, equal to the last octet of the address (ADR-0022)."
  type        = number
}

variable "ip" {
  description = "IPv4 address, inside 192.168.0.201 - 192.168.0.250 (ADR-0022)."
  type        = string
}

variable "cores" {
  description = "CPU cores."
  type        = number
}

variable "memory" {
  description = "Memory, in MiB."
  type        = number
}

variable "disk" {
  description = "Root disk size, in GB."
  type        = number
}

locals {
  # Downloaded to the host's `local` storage by platform/host/host.yaml, which
  # names the same file.
  template_file_id = "local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst"
}

resource "proxmox_virtual_environment_container" "this" {
  node_name     = "pve"
  vm_id         = var.vmid
  description   = "Managed by OpenTofu from the homelab repository."
  unprivileged  = true
  started       = true
  start_on_boot = true

  # Shown next to the container in the Proxmox UI, which can sort and filter
  # by them. Proxmox stores tags sorted, so they are sorted here too, or every
  # plan would show a change.
  tags = sort(["lxc", var.domain])

  initialization {
    hostname = var.name

    ip_config {
      ipv4 {
        address = "${var.ip}/24"
        gateway = "192.168.0.1"
      }
    }
  }

  # CPU and memory are changed in place, without recreating the container.
  cpu {
    cores = var.cores
  }

  memory {
    dedicated = var.memory
  }

  # A larger size grows the disk in place. A smaller one is also planned in
  # place, but Proxmox cannot shrink a disk, so the deploy agent refuses that
  # plan (ADR-0051).
  disk {
    datastore_id = "local-lvm"
    size         = var.disk
  }

  network_interface {
    name   = "eth0"
    bridge = "vmbr0"
  }

  # Docker, installed by the platform base role, needs nesting in an
  # unprivileged container. On create, bpg sends only `nesting=1`, the one
  # flag a token other than root@pam may set.
  features {
    nesting = true
  }

  operating_system {
    template_file_id = local.template_file_id
    type             = "debian"
  }

  lifecycle {
    # A new template would recreate every container. Only new containers use
    # it; existing ones are upgraded in place by apt.
    ignore_changes = [operating_system[0].template_file_id]
  }
}
