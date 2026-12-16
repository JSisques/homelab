# Every VM of every domain, defined in its <domain>/vm.yaml and created with
# the VM base module (ADR-0092). The inventory module checks them with the
# LXC containers: one name, address and VMID each (ADR-0022).
module "vm" {
  source   = "./platform/vm"
  for_each = module.lxc_inventory.vms

  name   = each.key
  domain = each.value.domain
  vmid   = each.value.vmid
  cores  = each.value.cores
  memory = each.value.memory
  disk   = each.value.disk
}
