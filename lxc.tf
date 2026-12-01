# Every LXC of every domain, defined in its <domain>/lxc.yaml (ADR-0025) and
# created with the LXC base module. A plan stops before any change if an
# inventory breaks the addressing plan (ADR-0022).
module "lxc_inventory" {
  source    = "./platform/lxc-inventory"
  directory = path.root
}

module "lxc" {
  source   = "./platform/lxc"
  for_each = module.lxc_inventory.hosts

  name   = each.key
  domain = each.value.domain
  vmid   = each.value.vmid
  ip     = each.value.ip
  cores  = each.value.cores
  memory = each.value.memory
  disk   = each.value.disk

  # Only for an LXC that declares one in its inventory (ADR-0065).
  firewall = each.value.firewall
}
