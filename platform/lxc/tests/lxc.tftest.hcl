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

  assert {
    condition     = proxmox_virtual_environment_container.this.network_interface[0].firewall == false && length(proxmox_virtual_environment_firewall_options.this) == 0 && length(proxmox_virtual_environment_firewall_rules.this) == 0
    error_message = "A container that declares no firewall must get none."
  }
}

# A container whose outbound is limited, as smith's is (ADR-0032, ADR-0065):
# inbound and outbound dropped except the declared rules and the monitoring
# paths every LXC uses.
run "container_with_outbound_firewall" {
  command = plan

  module {
    source = "./platform/lxc"
  }

  variables {
    name   = "smith"
    domain = "ai"
    vmid   = 207
    ip     = "192.168.0.207"
    cores  = 2
    memory = 4096
    disk   = 32
    firewall = {
      inbound = []
      outbound = [
        { dest = "192.168.0.206", port = 3128, comment = "Egress proxy" },
        { dest = "192.168.0.205", port = 443, comment = "Engram Cloud" },
      ]
    }
  }

  assert {
    condition     = proxmox_virtual_environment_container.this.network_interface[0].firewall == true
    error_message = "The container's interface must go through the Proxmox firewall."
  }

  assert {
    condition = (
      proxmox_virtual_environment_firewall_options.this[0].container_id == 207 &&
      proxmox_virtual_environment_firewall_options.this[0].enabled == true &&
      proxmox_virtual_environment_firewall_options.this[0].input_policy == "DROP" &&
      proxmox_virtual_environment_firewall_options.this[0].output_policy == "DROP"
    )
    error_message = "The firewall must be on, and drop what no rule accepts, inbound and outbound."
  }

  assert {
    condition = (
      proxmox_virtual_environment_firewall_options.this[0].ipfilter == true &&
      proxmox_virtual_environment_firewall_options.this[0].macfilter == true &&
      proxmox_virtual_environment_firewall_options.this[0].dhcp == false &&
      proxmox_virtual_environment_firewall_options.this[0].radv == false
    )
    error_message = "The container must not use another address or MAC, nor serve DHCP or router advertisements."
  }

  assert {
    condition = [
      for rule in proxmox_virtual_environment_firewall_rules.this[0].rule :
      "${rule.type} ${rule.action} ${rule.proto} ${coalesce(rule.source, "-")} ${coalesce(rule.dest, "-")}:${rule.dport}"
      ] == [
      "in ACCEPT tcp 192.168.0.202 -:12345",
      "out ACCEPT tcp - 192.168.0.202:3100",
      "out ACCEPT tcp - 192.168.0.206:3128",
      "out ACCEPT tcp - 192.168.0.205:443",
    ]
    error_message = "The rules must be Prometheus scraping Alloy, Alloy pushing to Loki, then the declared rules, and nothing else."
  }
}

# A container that only limits what reaches it, as engram does (ADR-0065):
# its outbound stays open.
run "container_with_inbound_firewall" {
  command = plan

  module {
    source = "./platform/lxc"
  }

  variables {
    name   = "engram"
    domain = "ai"
    vmid   = 205
    ip     = "192.168.0.205"
    cores  = 2
    memory = 1024
    disk   = 16
    firewall = {
      inbound = [
        { source = "192.168.0.0/24", port = 443, comment = "HTTPS from the LAN" },
      ]
    }
  }

  assert {
    condition = (
      proxmox_virtual_environment_firewall_options.this[0].input_policy == "DROP" &&
      proxmox_virtual_environment_firewall_options.this[0].output_policy == "ACCEPT"
    )
    error_message = "Without outbound rules, only the inbound must be dropped."
  }

  assert {
    condition = [
      for rule in proxmox_virtual_environment_firewall_rules.this[0].rule :
      "${rule.type} ${rule.action} ${rule.proto} ${coalesce(rule.source, "-")} ${coalesce(rule.dest, "-")}:${rule.dport}"
      ] == [
      "in ACCEPT tcp 192.168.0.202 -:12345",
      "in ACCEPT tcp 192.168.0.0/24 -:443",
    ]
    error_message = "With an open outbound, the rules must be Prometheus scraping Alloy, then the declared inbound rules."
  }
}
