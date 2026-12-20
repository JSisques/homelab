# Reads every <domain>/lxc.yaml, the single source of truth for LXC
# containers (ADR-0025), and every <domain>/vm.yaml, the same for VMs
# (ADR-0092), and refuses a plan that breaks the addressing plan (ADR-0022)
# across both. It needs no provider, so CI runs it with no Proxmox access.

variable "directory" {
  description = "Directory whose */lxc.yaml and */vm.yaml files are read: the repository root."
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
        # Optional (ADR-0065): null when unset, and when set to anything but
        # the shape below, which local.invalid_firewalls reports. Inbound
        # rules accept TCP from a source; outbound ones, when the key is set,
        # are the only TCP destinations allowed.
        has_firewall = lookup(host, "firewall", null) != null
        firewall = try({
          inbound = [
            for rule in lookup(host.firewall, "inbound", []) : {
              source  = tostring(rule.source)
              port    = tonumber(rule.port)
              comment = tostring(rule.comment)
            }
          ]
          outbound = lookup(host.firewall, "outbound", null) == null ? null : [
            for rule in host.firewall.outbound : {
              dest    = tostring(rule.dest)
              port    = tonumber(rule.port)
              comment = tostring(rule.comment)
            }
          ]
        }, null)
      }
    ]
  ])

  # Every <domain>/vm.yaml, in the shape of an lxc.yaml (ADR-0092). A VM
  # reads only these keys, and all are required: there is no default disk.
  vm_files = sort(fileset(var.directory, "*/vm.yaml"))

  vms = flatten([
    for inventory in local.vm_files : [
      for name, host in yamldecode(file("${var.directory}/${inventory}")).all.hosts : {
        name   = name
        file   = inventory
        domain = dirname(inventory)
        vmid   = try(tonumber(host.vmid), null)
        ip     = try(tostring(host.ip), null)
        cores  = try(tonumber(host.cores), null)
        memory = try(tonumber(host.memory), null)
        disk   = try(tonumber(host.disk), null)
        octet  = try(tonumber(regex("^192\\.168\\.0\\.([0-9]{1,3})$", tostring(host.ip))[0]), null)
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
        name  = name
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

  # An age identity decrypts the backups of a service. It stays in the .env
  # and the owner's password manager, and no LXC receives it, so a taken LXC
  # cannot read its own backups (ADR-0064, ADR-0099).
  age_identity_secrets = flatten([
    for lxc in local.secrets : [
      for key in coalesce(lxc.keys, []) : "${lxc.label}: ${key}" if endswith(key, "_AGE_IDENTITY")
    ]
  ])

  incomplete = [
    for host in local.hosts : "${host.name} (${host.file})"
    if anytrue([for value in [host.vmid, host.ip, host.cores, host.memory] : value == null])
  ]

  # A disk that is not a number is null too, so it is reported here.
  incomplete_vms = [
    for vm in local.vms : "${vm.name} (${vm.file})"
    if anytrue([for value in [vm.vmid, vm.ip, vm.cores, vm.memory, vm.disk] : value == null])
  ]

  # Every LXC and every VM: one name, address and VMID each, in one block of
  # addresses (ADR-0022, ADR-0092). The label names the file, so a duplicate
  # shows whether it is an LXC or a VM.
  machines = concat(
    [for host in local.hosts : { kind = "LXC", name = host.name, file = host.file, vmid = host.vmid, ip = host.ip, octet = host.octet, disk = host.disk }],
    [for vm in local.vms : { kind = "VM", name = vm.name, file = vm.file, vmid = vm.vmid, ip = vm.ip, octet = vm.octet, disk = vm.disk }],
  )

  # A firewall that is not the expected shape, has a key the module does not
  # read, or a rule whose address is not an IPv4 address or network, or whose
  # port is not a whole number from 1 to 65535. An unknown key is refused so a
  # typo such as "outbund" cannot leave the outbound open, nor "proto" turn
  # into a TCP rule. A name is refused: the Proxmox firewall filters by
  # address.
  firewall_keys = {
    for inventory in local.files : inventory => {
      for name, host in yamldecode(file("${var.directory}/${inventory}")).all.hosts : name => try(concat(
        tolist(setsubtract(keys(host.firewall), ["inbound", "outbound"])),
        flatten([for rule in lookup(host.firewall, "inbound", []) : tolist(setsubtract(keys(rule), ["source", "port", "comment"]))]),
        flatten([for rule in coalesce(lookup(host.firewall, "outbound", null), []) : tolist(setsubtract(keys(rule), ["dest", "port", "comment"]))]),
      ), ["invalid"]) if lookup(host, "firewall", null) != null
    }
  }

  invalid_firewalls = [
    for host in local.hosts : "${host.name} (${host.file})"
    if host.has_firewall && (length(local.firewall_keys[host.file][host.name]) > 0 || try(anytrue([
      for rule in concat(
        [for rule in host.firewall.inbound : { address = rule.source, port = rule.port }],
        [for rule in try([for rule in host.firewall.outbound : rule], []) : { address = rule.dest, port = rule.port }],
      ) :
      !can(cidrnetmask(strcontains(rule.address, "/") ? rule.address : "${rule.address}/32")) ||
      length(regexall("^[0-9.]+(/[0-9]+)?$", rule.address)) == 0 ||
      rule.port < 1 || rule.port > 65535 || floor(rule.port) != rule.port
    ]), true))
  ]

  # A VM without a disk is already reported as incomplete.
  invalid_disk = [
    for machine in local.machines : "${machine.name} (${machine.file})"
    if !(machine.kind == "VM" && machine.disk == null) && try(machine.disk < 1 || floor(machine.disk) != machine.disk, true)
  ]

  # The outputs, by name; a name used twice is refused below.
  by_name    = { for host in local.hosts : host.name => host... }
  vm_by_name = { for vm in local.vms : vm.name => vm... }

  # The checks below read every LXC and every VM together.
  machine_by_name = { for machine in local.machines : machine.name => machine.file... }
  by_ip           = { for machine in local.machines : machine.ip => "${machine.name} (${machine.file})"... if machine.ip != null }
  by_vmid         = { for machine in local.machines : tostring(machine.vmid) => "${machine.name} (${machine.file})"... if machine.vmid != null }

  duplicate_names = [for name, files in local.machine_by_name : "${name}: ${join(", ", files)}" if length(files) > 1]
  duplicate_ips   = [for ip, hosts in local.by_ip : "${ip}: ${join(", ", hosts)}" if length(hosts) > 1]
  duplicate_vmids = [for vmid, hosts in local.by_vmid : "${vmid}: ${join(", ", hosts)}" if length(hosts) > 1]

  outside_block = [
    for machine in local.machines : "${machine.name} (${machine.file}): ${machine.ip}"
    if machine.ip != null && !(machine.octet != null && machine.octet >= 201 && machine.octet <= 250)
  ]

  vmid_mismatch = [
    for machine in local.machines : "${machine.name} (${machine.file}): VMID ${machine.vmid}, address ${machine.ip}"
    if machine.vmid != null && machine.octet != null && machine.vmid != machine.octet
  ]
}

# Read only by the tests, which check which LXC receives which key (ADR-0034).
# The secrets themselves are written by platform/services.yaml, not OpenTofu.
output "secrets" {
  description = "The .env keys every LXC declares as secrets, by name; empty when it declares none."
  value = {
    for name, lists in { for lxc in local.secrets : lxc.name => coalesce(lxc.keys, [])... } :
    name => flatten(lists)
  }
}

# Read only by the tests, which assert which check refuses a fixture: a plan
# refused by any precondition of hosts satisfies expect_failures alone. Each
# list is what the precondition of the same name reports.
output "problems" {
  description = "What each check of hosts finds, by check; every list is empty when the inventories pass."
  value = {
    incomplete           = local.incomplete
    incomplete_vms       = local.incomplete_vms
    invalid_disk         = local.invalid_disk
    invalid_firewalls    = local.invalid_firewalls
    duplicate_names      = local.duplicate_names
    duplicate_ips        = local.duplicate_ips
    duplicate_vmids      = local.duplicate_vmids
    outside_block        = local.outside_block
    vmid_mismatch        = local.vmid_mismatch
    invalid_secrets      = local.invalid_secrets
    undeclared_secrets   = local.undeclared_secrets
    age_identity_secrets = local.age_identity_secrets
  }
}

output "vms" {
  description = "Every VM, by name, with its domain, vmid, ip, cores, memory and disk. The checks over both files are on hosts."
  value       = { for name, vms in local.vm_by_name : name => vms[0] }
}

output "hosts" {
  description = "Every LXC, by name, with its domain, vmid, ip, cores, memory, disk and firewall."
  value       = { for name, hosts in local.by_name : name => hosts[0] }

  precondition {
    condition     = length(local.incomplete) == 0
    error_message = "Every LXC must set vmid, ip, cores and memory: ${join("; ", local.incomplete)}."
  }

  precondition {
    condition     = length(local.incomplete_vms) == 0
    error_message = "Every VM must set vmid, ip, cores, memory and disk, each a number but ip (ADR-0092): ${join("; ", local.incomplete_vms)}."
  }

  precondition {
    condition     = length(local.invalid_disk) == 0
    error_message = "The disk of an LXC or a VM must be a whole number of GB: ${join("; ", local.invalid_disk)}."
  }

  precondition {
    condition     = length(local.invalid_firewalls) == 0
    error_message = "The firewall of an LXC must list inbound rules with source, port and comment, and outbound rules with dest, port and comment, and no other key; every address an IPv4 address or network, every port a number from 1 to 65535 (ADR-0065): ${join("; ", local.invalid_firewalls)}."
  }

  precondition {
    condition     = length(local.duplicate_names) == 0
    error_message = "An LXC or VM name is used twice: ${join("; ", local.duplicate_names)}."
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

  precondition {
    condition     = length(local.age_identity_secrets) == 0
    error_message = "No LXC may receive an age identity, which decrypts backups (ADR-0064, ADR-0099): ${join("; ", local.age_identity_secrets)}."
  }
}
