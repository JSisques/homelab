# Reads every <domain>/lxc.yaml, the single source of truth for LXC
# containers (ADR-0025), and refuses a plan that breaks the addressing plan
# (ADR-0022). It needs no provider, so CI runs it with no Proxmox access.

variable "directory" {
  description = "Directory whose */lxc.yaml files are read: the repository root."
  type        = string
}

locals {
  files = sort(fileset(var.directory, "*/lxc.yaml"))

  # One entry per LXC, from every file. OpenTofu reads only the keys it needs;
  # Ansible-only host variables in the same file are ignored.
  hosts = flatten([
    for inventory in local.files : [
      for name, host in yamldecode(file("${var.directory}/${inventory}")).all.hosts : {
        name   = name
        file   = inventory
        domain = dirname(inventory)
        vmid   = try(tonumber(host.vmid), null)
        ip     = try(tostring(host.ip), null)
        cores  = try(tonumber(host.cores), null)
        memory = try(tonumber(host.memory), null)
        # Optional, in GB; 8 when unset, the size of every LXC before it
        # could be set. Null when set to anything but a number.
        disk = try(tonumber(lookup(host, "disk", 8)), null)
        # Last octet, when the address is in 192.168.0.0/24.
        octet = try(tonumber(regex("^192\\.168\\.0\\.([0-9]{1,3})$", tostring(host.ip))[0]), null)
      }
    ]
  ])

  # The keys of .env.example: every KEY= line, not a commented one (ADR-0006).
  env_example_keys = [
    for match in regexall("(?m)^([A-Za-z_][A-Za-z0-9_]*)=", try(file("${var.directory}/.env.example"), "")) : match[0]
  ]

  # The .env keys each LXC declares as secrets (ADR-0034). Optional; null
  # when set to anything but a list. Kept out of local.hosts, which only holds
  # what OpenTofu needs.
  secrets = flatten([
    for inventory in local.files : [
      for name, host in yamldecode(file("${var.directory}/${inventory}")).all.hosts : {
        label = "${name} (${inventory})"
        keys  = try([for key in tolist(lookup(host, "secrets", [])) : tostring(key)], null)
      }
    ]
  ])

  invalid_secrets = [
    for lxc in local.secrets : lxc.label
    if try(anytrue([for key in lxc.keys : length(regexall("^[A-Za-z_][A-Za-z0-9_]*$", key)) == 0]), true)
  ]

  undeclared_secrets = flatten([
    for lxc in local.secrets : [
      for key in coalesce(lxc.keys, []) : "${lxc.label}: ${key}" if !contains(local.env_example_keys, key)
    ]
  ])

  incomplete = [
    for host in local.hosts : "${host.name} (${host.file})"
    if anytrue([for value in [host.vmid, host.ip, host.cores, host.memory] : value == null])
  ]

  invalid_disk = [
    for host in local.hosts : "${host.name} (${host.file})"
    if try(host.disk < 1 || floor(host.disk) != host.disk, true)
  ]

  by_name = { for host in local.hosts : host.name => host... }
  by_ip   = { for host in local.hosts : host.ip => "${host.name} (${host.file})"... if host.ip != null }
  by_vmid = { for host in local.hosts : tostring(host.vmid) => "${host.name} (${host.file})"... if host.vmid != null }

  duplicate_names = [for name, hosts in local.by_name : "${name}: ${join(", ", hosts[*].file)}" if length(hosts) > 1]
  duplicate_ips   = [for ip, hosts in local.by_ip : "${ip}: ${join(", ", hosts)}" if length(hosts) > 1]
  duplicate_vmids = [for vmid, hosts in local.by_vmid : "${vmid}: ${join(", ", hosts)}" if length(hosts) > 1]

  outside_block = [
    for host in local.hosts : "${host.name} (${host.file}): ${host.ip}"
    if host.ip != null && !(host.octet != null && host.octet >= 201 && host.octet <= 250)
  ]

  vmid_mismatch = [
    for host in local.hosts : "${host.name} (${host.file}): VMID ${host.vmid}, address ${host.ip}"
    if host.vmid != null && host.octet != null && host.vmid != host.octet
  ]
}

output "hosts" {
  description = "Every LXC, by name, with its domain, vmid, ip, cores, memory and disk."
  value       = { for name, hosts in local.by_name : name => hosts[0] }

  precondition {
    condition     = length(local.incomplete) == 0
    error_message = "Every LXC must set vmid, ip, cores and memory: ${join("; ", local.incomplete)}."
  }

  precondition {
    condition     = length(local.invalid_disk) == 0
    error_message = "The disk of an LXC must be a whole number of GB: ${join("; ", local.invalid_disk)}."
  }

  precondition {
    condition     = length(local.duplicate_names) == 0
    error_message = "An LXC name is used twice: ${join("; ", local.duplicate_names)}."
  }

  precondition {
    condition     = length(local.duplicate_ips) == 0
    error_message = "An IP address is used twice: ${join("; ", local.duplicate_ips)}."
  }

  precondition {
    condition     = length(local.duplicate_vmids) == 0
    error_message = "A VMID is used twice: ${join("; ", local.duplicate_vmids)}."
  }

  precondition {
    condition     = length(local.outside_block) == 0
    error_message = "Every address must be inside 192.168.0.201 - 192.168.0.250 (ADR-0022): ${join("; ", local.outside_block)}."
  }

  precondition {
    condition     = length(local.vmid_mismatch) == 0
    error_message = "The VMID must equal the last octet of the address (ADR-0022): ${join("; ", local.vmid_mismatch)}."
  }

  precondition {
    condition     = length(local.invalid_secrets) == 0
    error_message = "The secrets of an LXC must be a list of .env keys: ${join("; ", local.invalid_secrets)}."
  }

  precondition {
    condition     = length(local.undeclared_secrets) == 0
    error_message = "Every secret an LXC declares must be in .env.example (ADR-0034): ${join("; ", local.undeclared_secrets)}."
  }
}
