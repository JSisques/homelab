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

variable "firewall" {
  description = <<-EOT
    The Proxmox firewall of the LXC (ADR-0065), from its lxc.yaml, or null for
    none. Inbound, everything is dropped except the inbound rules; outbound,
    everything is accepted, unless outbound is set: then everything is
    dropped except the outbound rules, DNS included. Either way the
    monitoring paths every LXC uses are accepted. Every rule is TCP.
  EOT
  type = object({
    inbound = optional(list(object({
      source  = string
      port    = number
      comment = string
    })), [])
    outbound = optional(list(object({
      dest    = string
      port    = number
      comment = string
    })))
  })
  default = null
}

locals {
  # Downloaded to the host's `local` storage by platform/host/host.yaml, which
  # names the same file.
  template_file_id = "local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst"

  # The monitoring LXC (ADR-0022, ADR-0047): Prometheus scrapes Alloy on
  # 12345 from it, and Alloy pushes the journal to its Loki on 3100.
  monitoring_ip = "192.168.0.202"

  # Monitoring first, then the LXC's own rules, inbound before outbound.
  firewall_rules = var.firewall == null ? [] : concat(
    [{ type = "in", source = local.monitoring_ip, dest = null, port = 12345, comment = "Prometheus scrapes Alloy (monitoring)" }],
    var.firewall.outbound == null ? [] : [
      { type = "out", source = null, dest = local.monitoring_ip, port = 3100, comment = "Alloy pushes the journal to Loki (monitoring)" },
    ],
    [for rule in var.firewall.inbound : { type = "in", source = rule.source, dest = null, port = rule.port, comment = rule.comment }],
    [for rule in coalesce(var.firewall.outbound, []) : { type = "out", source = null, dest = rule.dest, port = rule.port, comment = rule.comment }],
  )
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
    # Through the Proxmox firewall only when the LXC declares one (ADR-0065).
    # Its rules are applied on the host, where root in the container cannot
    # change them (ADR-0032).
    firewall = var.firewall != null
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

# The rules first, so the firewall is never on without them. They take effect
# only while the datacenter firewall is enabled, which platform/host/host.yaml
# does (ADR-0065). The token needs only VM.Config.Network for both.
resource "proxmox_virtual_environment_firewall_rules" "this" {
  count = var.firewall == null ? 0 : 1

  node_name    = proxmox_virtual_environment_container.this.node_name
  container_id = proxmox_virtual_environment_container.this.vm_id

  dynamic "rule" {
    for_each = local.firewall_rules

    content {
      type    = rule.value.type
      action  = "ACCEPT"
      proto   = "tcp"
      source  = rule.value.source
      dest    = rule.value.dest
      dport   = tostring(rule.value.port)
      comment = rule.value.comment
    }
  }
}

resource "proxmox_virtual_environment_firewall_options" "this" {
  count = var.firewall == null ? 0 : 1

  node_name    = proxmox_virtual_environment_container.this.node_name
  container_id = proxmox_virtual_environment_container.this.vm_id

  enabled = true
  # What no rule accepts is dropped. Replies to an accepted connection are
  # always let through.
  input_policy  = "DROP"
  output_policy = var.firewall.outbound == null ? "ACCEPT" : "DROP"

  # Only the address and MAC Proxmox gave the container, so root inside it
  # cannot take another LXC's address. It serves no DHCP or router
  # advertisements, and has no IPv6 neighbour discovery: it has no IPv6.
  ipfilter  = true
  macfilter = true
  dhcp      = false
  radv      = false
  ndp       = false

  depends_on = [proxmox_virtual_environment_firewall_rules.this]
}
