# Tests of the inventory rules (ADR-0022, ADR-0025) over fixture inventories,
# run from the repository root with
# `tofu test -test-directory=platform/lxc/tests`. They need no provider.

run "inventory_reads_every_domain" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/valid"
  }

  assert {
    condition     = keys(output.hosts) == ["db", "web"]
    error_message = "Every LXC of every lxc.yaml must be read."
  }

  assert {
    condition     = output.hosts["web"].vmid == 205 && output.hosts["web"].ip == "192.168.0.205"
    error_message = "An LXC at .205 must keep VMID 205."
  }

  assert {
    condition     = output.hosts["db"].cores == 1 && output.hosts["db"].memory == 512
    error_message = "CPU and memory must come from the definition."
  }

  assert {
    condition     = output.hosts["db"].disk == 32
    error_message = "The disk size must come from the definition."
  }

  assert {
    condition     = output.hosts["web"].disk == 8
    error_message = "An LXC without disk must keep 8 GB."
  }

  assert {
    condition     = output.hosts["web"].domain == "web" && output.hosts["db"].domain == "data"
    error_message = "The domain of an LXC must be the folder of its lxc.yaml."
  }

  assert {
    condition     = output.hosts["web"].firewall == null
    error_message = "An LXC without firewall must get none."
  }

  assert {
    condition = (
      output.hosts["db"].firewall.inbound[0].source == "192.168.0.0/24" &&
      output.hosts["db"].firewall.inbound[0].port == 5432 &&
      output.hosts["db"].firewall.outbound[0].dest == "192.168.0.205" &&
      output.hosts["db"].firewall.outbound[0].port == 443 &&
      output.hosts["db"].firewall.outbound[0].comment == "The web LXC"
    )
    error_message = "The firewall rules must come from the definition."
  }

  assert {
    condition     = keys(output.vms) == ["backup"]
    error_message = "Every VM of every vm.yaml must be read, and no LXC with them."
  }

  assert {
    condition = (
      output.vms["backup"].domain == "store" &&
      output.vms["backup"].vmid == 211 && output.vms["backup"].ip == "192.168.0.211" &&
      output.vms["backup"].cores == 2 && output.vms["backup"].memory == 4096 && output.vms["backup"].disk == 32
    )
    error_message = "A VM must get its domain, VMID, address, CPU, memory and disk from its vm.yaml."
  }
}

# The VM of Proxmox Backup Server, as ADR-0092 sizes it.
run "pbs_vm" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "."
  }

  assert {
    condition     = contains(keys(output.vms), "pbs") && output.vms["pbs"].domain == "storage"
    error_message = "storage/vm.yaml must define the pbs VM."
  }

  assert {
    condition     = output.vms["pbs"].vmid == 211 && output.vms["pbs"].ip == "192.168.0.211"
    error_message = "The pbs VM must be VMID 211 at 192.168.0.211 (ADR-0092)."
  }

  assert {
    condition     = output.vms["pbs"].cores == 2 && output.vms["pbs"].memory == 4096 && output.vms["pbs"].disk == 32
    error_message = "The pbs VM must have 2 cores, 4096 MiB of memory and a 32 GB disk (ADR-0092)."
  }
}

# The repository's own inventories, not a fixture: the bootstrap targets the
# control LXC by this name (ADR-0011), at the address ADR-0022 gives it.
run "control_lxc" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "."
  }

  assert {
    condition     = contains(keys(output.hosts), "control")
    error_message = "control/lxc.yaml must define the control LXC."
  }

  assert {
    condition     = output.hosts["control"].vmid == 201 && output.hosts["control"].ip == "192.168.0.201"
    error_message = "The control LXC must be VMID 201 at 192.168.0.201 (ADR-0022)."
  }
}

# The monitoring LXC as ADR-0047 sizes it, at the address ADR-0022 gives it.
run "monitoring_lxc" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "."
  }

  assert {
    condition     = contains(keys(output.hosts), "monitoring")
    error_message = "monitoring/lxc.yaml must define the monitoring LXC."
  }

  assert {
    condition     = output.hosts["monitoring"].vmid == 202 && output.hosts["monitoring"].ip == "192.168.0.202"
    error_message = "The monitoring LXC must be VMID 202 at 192.168.0.202 (ADR-0022, ADR-0047)."
  }

  assert {
    condition     = output.hosts["monitoring"].cores == 2 && output.hosts["monitoring"].memory == 4096 && output.hosts["monitoring"].disk == 32
    error_message = "The monitoring LXC must have 2 cores, 4096 MiB of memory and 32 GB of disk (ADR-0047)."
  }
}

# The two AdGuard Home replicas, each in its own LXC (ADR-0002), at the
# addresses and sizes ADR-0060 gives them.
run "adguard_home_lxcs" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "."
  }

  assert {
    condition     = contains(keys(output.hosts), "adguard-home-1") && contains(keys(output.hosts), "adguard-home-2")
    error_message = "network/lxc.yaml must define the adguard-home-1 and adguard-home-2 LXC containers."
  }

  assert {
    condition     = output.hosts["adguard-home-1"].vmid == 203 && output.hosts["adguard-home-1"].ip == "192.168.0.203"
    error_message = "The adguard-home-1 LXC must be VMID 203 at 192.168.0.203 (ADR-0060)."
  }

  assert {
    condition     = output.hosts["adguard-home-2"].vmid == 204 && output.hosts["adguard-home-2"].ip == "192.168.0.204"
    error_message = "The adguard-home-2 LXC must be VMID 204 at 192.168.0.204 (ADR-0060)."
  }

  assert {
    condition = alltrue([for name in ["adguard-home-1", "adguard-home-2"] :
    output.hosts[name].cores == 1 && output.hosts[name].memory == 512 && output.hosts[name].disk == 8])
    error_message = "Each AdGuard Home LXC must have 1 core, 512 MiB of memory and 8 GB of disk (ADR-0060)."
  }
}

# The egress proxy, at the address and size ADR-0061 gives it. CT 207 stays
# free for smith, the only client the proxy accepts.
run "egress_proxy_lxc" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "."
  }

  assert {
    condition     = contains(keys(output.hosts), "egress-proxy")
    error_message = "network/lxc.yaml must define the egress-proxy LXC."
  }

  assert {
    condition     = output.hosts["egress-proxy"].vmid == 206 && output.hosts["egress-proxy"].ip == "192.168.0.206"
    error_message = "The egress-proxy LXC must be VMID 206 at 192.168.0.206 (ADR-0061)."
  }

  assert {
    condition     = output.hosts["egress-proxy"].cores == 1 && output.hosts["egress-proxy"].memory == 512 && output.hosts["egress-proxy"].disk == 8
    error_message = "The egress-proxy LXC must have 1 core, 512 MiB of memory and 8 GB of disk (ADR-0061)."
  }

  assert {
    condition     = alltrue([for name, host in output.hosts : name == "smith" || (host.vmid != 207 && host.ip != "192.168.0.207")])
    error_message = "CT 207 and 192.168.0.207 are reserved for the smith LXC, the only client of the egress proxy (ADR-0061)."
  }
}

# The Tailscale subnet router, at the address and size issue #206 gives it
# (ADR-0082). CT 208 and 192.168.0.208 stay reserved for it.
run "tailscale_lxc" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "."
  }

  assert {
    condition     = contains(keys(output.hosts), "tailscale")
    error_message = "network/lxc.yaml must define the tailscale LXC."
  }

  assert {
    condition     = output.hosts["tailscale"].vmid == 208 && output.hosts["tailscale"].ip == "192.168.0.208"
    error_message = "The tailscale LXC must be VMID 208 at 192.168.0.208 (ADR-0082)."
  }

  assert {
    condition     = output.hosts["tailscale"].cores == 1 && output.hosts["tailscale"].memory == 512 && output.hosts["tailscale"].disk == 8
    error_message = "The tailscale LXC must have 1 core, 512 MiB of memory and 8 GB of disk (ADR-0082)."
  }

  assert {
    condition     = alltrue([for name, host in output.hosts : name == "tailscale" || (host.vmid != 208 && host.ip != "192.168.0.208")])
    error_message = "CT 208 and 192.168.0.208 belong to the tailscale LXC alone (issue #206)."
  }

  # The key the role joins the tailnet with once, and only the tailscale LXC
  # receives it (ADR-0034, ADR-0082).
  assert {
    condition     = output.secrets["tailscale"] == ["TAILSCALE_AUTH_KEY"]
    error_message = "The tailscale LXC must declare TAILSCALE_AUTH_KEY, the pre-authorized single-use key it joins the tailnet with (ADR-0082)."
  }

  assert {
    condition     = alltrue([for name, keys in output.secrets : name == "tailscale" || !contains(keys, "TAILSCALE_AUTH_KEY")])
    error_message = "Only the tailscale LXC may declare TAILSCALE_AUTH_KEY (ADR-0034)."
  }
}

# The admin WireGuard VPN server, at the address and size issue #209 gives it
# (ADR-0083). CT 209 and 192.168.0.209 stay reserved for it.
run "wireguard_lxc" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "."
  }

  assert {
    condition     = contains(keys(output.hosts), "wireguard")
    error_message = "network/lxc.yaml must define the wireguard LXC."
  }

  assert {
    condition     = output.hosts["wireguard"].vmid == 209 && output.hosts["wireguard"].ip == "192.168.0.209"
    error_message = "The wireguard LXC must be VMID 209 at 192.168.0.209 (ADR-0083)."
  }

  assert {
    condition     = output.hosts["wireguard"].cores == 1 && output.hosts["wireguard"].memory == 512 && output.hosts["wireguard"].disk == 8
    error_message = "The wireguard LXC must have 1 core, 512 MiB of memory and 8 GB of disk (ADR-0083)."
  }

  assert {
    condition     = alltrue([for name, host in output.hosts : name == "wireguard" || (host.vmid != 209 && host.ip != "192.168.0.209")])
    error_message = "CT 209 and 192.168.0.209 belong to the wireguard LXC alone (issue #209)."
  }

  # The server's WireGuard private key and the token that keeps
  # vpn.jsisques.net at the home's public IP, and only the wireguard LXC
  # receives them (ADR-0034, ADR-0083).
  assert {
    condition     = output.secrets["wireguard"] == ["WIREGUARD_PRIVATE_KEY", "CLOUDFLARE_DDNS_API_TOKEN"]
    error_message = "The wireguard LXC must declare WIREGUARD_PRIVATE_KEY, the server's WireGuard private key, and CLOUDFLARE_DDNS_API_TOKEN, the token of vpn.jsisques.net (ADR-0083)."
  }

  assert {
    condition     = alltrue([for name, keys in output.secrets : name == "wireguard" || !contains(keys, "WIREGUARD_PRIVATE_KEY")])
    error_message = "Only the wireguard LXC may declare WIREGUARD_PRIVATE_KEY (ADR-0034)."
  }

  # Its own token, not the certificates' CLOUDFLARE_DNS_API_TOKEN, so a leak
  # of one does not grant the other's use (issue #210).
  assert {
    condition     = alltrue([for name, keys in output.secrets : name == "wireguard" || !contains(keys, "CLOUDFLARE_DDNS_API_TOKEN")])
    error_message = "Only the wireguard LXC may declare CLOUDFLARE_DDNS_API_TOKEN (ADR-0034)."
  }

  assert {
    condition     = !contains(output.secrets["wireguard"], "CLOUDFLARE_DNS_API_TOKEN")
    error_message = "The wireguard LXC uses CLOUDFLARE_DDNS_API_TOKEN, never the certificates' CLOUDFLARE_DNS_API_TOKEN (issue #210)."
  }
}

# The shared Traefik, at the address and size issue #212 gives it
# (ADR-0084). CT 210 and 192.168.0.210 stay reserved for it.
run "traefik_lxc" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "."
  }

  assert {
    condition     = contains(keys(output.hosts), "traefik") && output.hosts["traefik"].domain == "network"
    error_message = "network/lxc.yaml must define the traefik LXC."
  }

  assert {
    condition     = output.hosts["traefik"].vmid == 210 && output.hosts["traefik"].ip == "192.168.0.210"
    error_message = "The traefik LXC must be VMID 210 at 192.168.0.210 (ADR-0084)."
  }

  assert {
    condition     = output.hosts["traefik"].cores == 1 && output.hosts["traefik"].memory == 1024 && output.hosts["traefik"].disk == 8
    error_message = "The traefik LXC must have 1 core, 1024 MiB of memory and 8 GB of disk (ADR-0084)."
  }

  assert {
    condition     = alltrue([for name, host in output.hosts : name == "traefik" || (host.vmid != 210 && host.ip != "192.168.0.210")])
    error_message = "CT 210 and 192.168.0.210 belong to the traefik LXC alone (issue #212)."
  }

  # The token of the DNS-01 challenge for the wildcard certificate, and no
  # other key (ADR-0034, ADR-0084).
  assert {
    condition     = output.secrets["traefik"] == ["CLOUDFLARE_DNS_API_TOKEN"]
    error_message = "The traefik LXC must declare CLOUDFLARE_DNS_API_TOKEN, the token of the wildcard certificate, and no other key (ADR-0084)."
  }

  # Only 80 and 443 from the LAN, where both VPNs arrive masqueraded, and
  # 8080 from Prometheus alone, for Traefik's metrics; the LXC module adds
  # Alloy's port for Prometheus. Its outbound stays open, for Let's Encrypt
  # and the backends (issue #212, #215, ADR-0065).
  assert {
    condition = (
      [for rule in output.hosts["traefik"].firewall.inbound : "${rule.source}:${rule.port}"] == ["192.168.0.0/24:80", "192.168.0.0/24:443", "192.168.0.202:8080"] &&
      output.hosts["traefik"].firewall.outbound == null
    )
    error_message = "The traefik LXC must accept only 80 and 443 from the LAN and 8080 from Prometheus, and keep its outbound open (issue #212, #215)."
  }
}

# The engram LXC, at the address AdGuard Home resolves engram.homelab.jsisques.net
# to (ADR-0060), and the size ADR-0063 gives it.
run "engram_lxc" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "."
  }

  assert {
    condition     = contains(keys(output.hosts), "engram") && output.hosts["engram"].domain == "ai"
    error_message = "ai/lxc.yaml must define the engram LXC."
  }

  assert {
    condition     = output.hosts["engram"].vmid == 205 && output.hosts["engram"].ip == "192.168.0.205"
    error_message = "The engram LXC must be VMID 205 at 192.168.0.205, the address of engram.homelab.jsisques.net in AdGuard Home (ADR-0060)."
  }

  assert {
    condition     = output.hosts["engram"].cores == 2 && output.hosts["engram"].memory == 1024 && output.hosts["engram"].disk == 16
    error_message = "The engram LXC must have 2 cores, 1024 MiB of memory and 16 GB of disk (ADR-0063)."
  }

  assert {
    condition = (
      length(output.hosts["engram"].firewall.inbound) == 1 &&
      output.hosts["engram"].firewall.inbound[0].source == "192.168.0.0/24" &&
      output.hosts["engram"].firewall.inbound[0].port == 443 &&
      output.hosts["engram"].firewall.outbound == null
    )
    error_message = "The engram LXC must accept only 443 from the LAN, and keep its outbound open (ADR-0065)."
  }
}

# hermes, the personal assistant, at the address and size ADR-0094 gives it,
# never inside smith. Its firewall lets it out only to the egress proxy, on
# its three ports, to Proxmox Backup Server and to the MCP server of
# hermes-gateway (ADR-0095); Loki and Prometheus are added by the LXC module.
run "hermes_lxc" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "."
  }

  assert {
    condition     = contains(keys(output.hosts), "hermes") && output.hosts["hermes"].domain == "ai"
    error_message = "ai/lxc.yaml must define the hermes LXC."
  }

  assert {
    condition     = output.hosts["hermes"].vmid == 212 && output.hosts["hermes"].ip == "192.168.0.212"
    error_message = "The hermes LXC must be VMID 212 at 192.168.0.212 (ADR-0094)."
  }

  assert {
    condition     = output.hosts["hermes"].cores == 2 && output.hosts["hermes"].memory == 6144 && output.hosts["hermes"].disk == 32
    error_message = "The hermes LXC must have 2 cores, 6144 MiB of memory and 32 GB of disk (ADR-0094, #289)."
  }

  assert {
    condition = (
      length(output.hosts["hermes"].firewall.inbound) == 0 &&
      [for rule in output.hosts["hermes"].firewall.outbound : "${rule.dest}:${rule.port}"] == ["192.168.0.206:3128", "192.168.0.206:3129", "192.168.0.206:3130", "192.168.0.211:8007", "192.168.0.213:8000"]
    )
    error_message = "The hermes LXC must accept nothing inbound and reach only the egress proxy, on its general, registry and browse ports, Proxmox Backup Server and the MCP server of hermes-gateway (ADR-0099, ADR-0094, ADR-0095, #290)."
  }

  # Hermes's own keys and the backup's, and only its LXC receives them
  # (ADR-0034, ADR-0099, ADR-0094).
  assert {
    condition = output.secrets["hermes"] == [
      "HERMES_OPENAI_API_KEY",
      "HERMES_TELEGRAM_BOT_TOKEN",
      "HERMES_TELEGRAM_CHAT_ID",
      "HERMES_NAS_PASSWORD",
      "PBS_SERVICE_BACKUP_PASSWORD",
      "PBS_ENCRYPTION_KEY",
      "SERVICE_BACKUP_AWS_ACCESS_KEY_ID",
      "SERVICE_BACKUP_AWS_SECRET_ACCESS_KEY",
    ]
    error_message = "The hermes LXC must declare exactly its OpenAI key, its bot token, the owner's chat, the password of the NAS user hermes, and the four keys of the service backups (ADR-0034, ADR-0099, ADR-0094)."
  }

  # The gateway's keys are hermes-gateway's alone: Hermes never holds the
  # token that approves its plans (ADR-0095).
  assert {
    condition = alltrue([for name, keys in output.secrets : length([
      for key in keys : key
      if startswith(key, "HERMES_") && (startswith(key, "HERMES_GATEWAY_") ? name != "hermes-gateway" : name != "hermes")
    ]) == 0])
    error_message = "Only the hermes LXC may declare a HERMES_ key, and only the hermes-gateway LXC a HERMES_GATEWAY_ key (ADR-0034, ADR-0094, ADR-0095)."
  }
}

# hermes-gateway, at the address and size ADR-0095 gives it. Only hermes
# reaches its MCP server, besides the Alloy port the LXC module opens to
# Prometheus; it reaches only the egress proxy's general port and Proxmox
# Backup Server.
run "hermes_gateway_lxc" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "."
  }

  assert {
    condition     = contains(keys(output.hosts), "hermes-gateway") && output.hosts["hermes-gateway"].domain == "ai"
    error_message = "ai/lxc.yaml must define the hermes-gateway LXC."
  }

  assert {
    condition = (
      output.hosts["hermes-gateway"].vmid == 213 && output.hosts["hermes-gateway"].ip == "192.168.0.213" &&
      output.hosts["hermes-gateway"].cores == 1 && output.hosts["hermes-gateway"].memory == 512 && output.hosts["hermes-gateway"].disk == 8
    )
    error_message = "The hermes-gateway LXC must be VMID 213 at 192.168.0.213, with 1 core, 512 MiB of memory and 8 GB of disk (ADR-0095)."
  }

  assert {
    condition = (
      [for rule in output.hosts["hermes-gateway"].firewall.inbound : "${rule.source}:${rule.port}"] == ["192.168.0.212:8000"] &&
      [for rule in output.hosts["hermes-gateway"].firewall.outbound : "${rule.dest}:${rule.port}"] == ["192.168.0.206:3128", "192.168.0.211:8007"]
    )
    error_message = "The hermes-gateway LXC must accept only hermes on its MCP port, and reach only the egress proxy's general port and Proxmox Backup Server (ADR-0099, ADR-0095)."
  }

  assert {
    condition = output.secrets["hermes-gateway"] == [
      "HERMES_GATEWAY_TELEGRAM_BOT_TOKEN",
      "HERMES_GATEWAY_TELEGRAM_CHAT_ID",
      "HERMES_GATEWAY_GMAIL_CLIENT_ID",
      "HERMES_GATEWAY_GMAIL_CLIENT_SECRET",
      "HERMES_GATEWAY_GMAIL_REFRESH_TOKEN",
      "PBS_SERVICE_BACKUP_PASSWORD",
      "PBS_ENCRYPTION_KEY",
      "SERVICE_BACKUP_AWS_ACCESS_KEY_ID",
      "SERVICE_BACKUP_AWS_SECRET_ACCESS_KEY",
    ]
    error_message = "The hermes-gateway LXC must declare exactly its bot token, the owner's chat, the Gmail OAuth client and refresh token, and the four keys of the service backups (ADR-0034, ADR-0099, ADR-0095)."
  }
}

# smith at the address ADR-0061 reserves for it, the only client of the egress
# proxy. Its firewall lets it out only to the proxy and to Engram Cloud
# (ADR-0032, ADR-0065); Loki and Prometheus are added by the LXC module.
run "smith_lxc" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "."
  }

  assert {
    condition     = contains(keys(output.hosts), "smith") && output.hosts["smith"].domain == "ai"
    error_message = "ai/lxc.yaml must define the smith LXC."
  }

  assert {
    condition     = output.hosts["smith"].vmid == 207 && output.hosts["smith"].ip == "192.168.0.207"
    error_message = "The smith LXC must be VMID 207 at 192.168.0.207, the only client of the egress proxy (ADR-0061)."
  }

  assert {
    condition     = output.hosts["smith"].cores == 2 && output.hosts["smith"].memory == 4096 && output.hosts["smith"].disk == 32
    error_message = "The smith LXC must have 2 cores, 4096 MiB of memory and 32 GB of disk (ADR-0065)."
  }

  assert {
    condition = (
      length(output.hosts["smith"].firewall.inbound) == 0 &&
      [for rule in output.hosts["smith"].firewall.outbound : "${rule.dest}:${rule.port}"] == ["192.168.0.206:3128", "192.168.0.206:3129", "192.168.0.205:443"]
    )
    error_message = "The smith LXC must accept nothing inbound and reach only the egress proxy, on its two ports, and Engram Cloud (ADR-0032, ADR-0065, ADR-0073)."
  }

  # smith's credentials, and only smith's LXC receives them (ADR-0034, ADR-0035,
  # ADR-0058).
  assert {
    condition = output.secrets["smith"] == [
      "SMITH_WORK_APP_PRIVATE_KEY",
      "SMITH_NOTIFY_APP_PRIVATE_KEY",
      "SMITH_TELEGRAM_BOT_TOKEN",
      "SMITH_TELEGRAM_CHAT_ID",
      "SMITH_ENGRAM_TOKEN",
      "SMITH_CLAUDE_CODE_OAUTH_TOKEN",
    ]
    error_message = "The smith LXC must declare exactly its six keys: both GitHub App private keys, the notification bot token and the owner's chat it sends to, the Engram managed token and the Claude Code token, which every model smith uses runs on (ADR-0035, ADR-0066, ADR-0069, ADR-0071)."
  }

  assert {
    condition     = alltrue([for name, keys in output.secrets : name == "smith" || alltrue([for key in keys : !startswith(key, "SMITH_")])])
    error_message = "Only the smith LXC may declare a SMITH_ key (ADR-0034)."
  }
}

run "duplicate_ip" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/duplicate-ip"
  }

  expect_failures = [output.hosts]
}

run "duplicate_vmid" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/duplicate-vmid"
  }

  expect_failures = [output.hosts]
}

run "duplicate_name" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/duplicate-name"
  }

  expect_failures = [output.hosts]
}

run "address_outside_the_homelab_block" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/outside-block"
  }

  expect_failures = [output.hosts]
}

run "vmid_not_the_last_octet" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/vmid-mismatch"
  }

  expect_failures = [output.hosts]
}

run "missing_key" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/incomplete"
  }

  expect_failures = [output.hosts]
}

run "disk_not_a_whole_number_of_gb" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/invalid-disk"
  }

  expect_failures = [output.hosts]
}

# The valid fixture declares secrets listed in its .env.example, and passes.
# Here one is only in a comment there (ADR-0034).
run "secret_missing_from_env_example" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/undeclared-secret"
  }

  expect_failures = [output.hosts]
}

# An age identity decrypts the backups of a service: no LXC may receive one,
# so a taken LXC cannot read its own backups in S3 (ADR-0064, ADR-0099).
run "age_identity_declared_as_secret" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/age-identity-secret"
  }

  expect_failures = [output.hosts]

  assert {
    condition     = output.problems.age_identity_secrets == ["web (web/lxc.yaml): WEB_BACKUP_AGE_IDENTITY"]
    error_message = "An age identity declared as a secret must be refused by the age identity check."
  }
}

run "firewall_port_not_a_number" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/invalid-firewall"
  }

  expect_failures = [output.hosts]
}

run "firewall_address_not_an_ip" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/invalid-firewall-address"
  }

  expect_failures = [output.hosts]
}

# A misspelled key would otherwise leave the outbound open.
run "firewall_unknown_key" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/firewall-unknown-key"
  }

  expect_failures = [output.hosts]
}

# A rule key the module does not read, such as proto, would otherwise become
# a TCP rule.
run "firewall_rule_unknown_key" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/firewall-rule-unknown-key"
  }

  expect_failures = [output.hosts]
}

run "firewall_port_zero" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/firewall-port-zero"
  }

  expect_failures = [output.hosts]
}

run "secrets_not_a_list" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/invalid-secrets"
  }

  expect_failures = [output.hosts]
}

# A VM in a vm.yaml and an LXC in an lxc.yaml share a name (ADR-0092).
run "vm_and_lxc_share_a_name" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/vm-duplicate-name"
  }

  expect_failures = [output.hosts]

  assert {
    condition     = output.problems.duplicate_names == ["web: web/lxc.yaml, store/vm.yaml"]
    error_message = "An LXC and a VM with one name must be refused by the name check."
  }
}

# A VM and an LXC share an address (ADR-0092). Two machines on one address
# cannot both have the VMID of its last octet, so the VMID check fires too:
# the assert names the address check.
run "vm_and_lxc_share_an_address" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/vm-duplicate-ip"
  }

  expect_failures = [output.hosts]

  assert {
    condition     = output.problems.duplicate_ips == ["192.168.0.205: web (web/lxc.yaml), backup (store/vm.yaml)"]
    error_message = "An LXC and a VM on one address must be refused by the address check."
  }
}

# A VM and an LXC share a VMID (ADR-0092). As above, the VMID of one of them
# is not its last octet: the assert names the VMID check.
run "vm_and_lxc_share_a_vmid" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/vm-duplicate-vmid"
  }

  expect_failures = [output.hosts]

  assert {
    condition     = output.problems.duplicate_vmids == ["205: web (web/lxc.yaml), backup (store/vm.yaml)"]
    error_message = "An LXC and a VM with one VMID must be refused by the VMID check."
  }
}

# The VMID of a VM is not the last octet of its address (ADR-0022, ADR-0092).
run "vm_vmid_not_the_last_octet" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/vm-vmid-mismatch"
  }

  expect_failures = [output.hosts]

  assert {
    condition     = output.problems.vmid_mismatch == ["backup (store/vm.yaml): VMID 211, address 192.168.0.212"]
    error_message = "A VM whose VMID is not its last octet must be refused by the octet check."
  }
}

# A VM outside 192.168.0.201 - 192.168.0.250 (ADR-0022).
run "vm_address_outside_the_homelab_block" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/vm-outside-block"
  }

  expect_failures = [output.hosts]

  assert {
    condition     = output.problems.outside_block == ["backup (store/vm.yaml): 192.168.0.100"]
    error_message = "A VM outside the homelab block must be refused by the block check."
  }
}

# A VM without disk: unlike an LXC, a VM has no default size.
run "vm_missing_key" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/vm-incomplete"
  }

  expect_failures = [output.hosts]

  assert {
    condition     = output.problems.incomplete_vms == ["backup (store/vm.yaml)"]
    error_message = "A VM without disk must be refused as incomplete."
  }
}

# The disk of a VM in whole GB, as for an LXC.
run "vm_disk_not_a_whole_number_of_gb" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/vm-invalid-disk"
  }

  expect_failures = [output.hosts]

  assert {
    condition     = output.problems.invalid_disk == ["backup (store/vm.yaml)"]
    error_message = "A VM disk of 32.5 GB must be refused by the disk check."
  }
}

# The same VM name in two vm.yaml files.
run "vm_name_in_two_vm_files" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/vm-name-in-two-vm-files"
  }

  expect_failures = [output.hosts]

  assert {
    condition     = output.problems.duplicate_names == ["pbs: backup/vm.yaml, store/vm.yaml"]
    error_message = "One VM name in two vm.yaml files must be refused by the name check."
  }
}

# A VM disk of 0 GB.
run "vm_disk_zero" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/vm-disk-zero"
  }

  expect_failures = [output.hosts]

  assert {
    condition     = output.problems.invalid_disk == ["pbs (store/vm.yaml)"]
    error_message = "A VM disk of 0 GB must be refused by the disk check."
  }
}

# Two VMs of one vm.yaml share an address. The VMID of one is not its last
# octet: the assert names the address check.
run "two_vms_share_an_address" {
  command = plan

  module {
    source = "./platform/lxc-inventory"
  }

  variables {
    directory = "platform/lxc/tests/fixtures/two-vms-share-an-address"
  }

  expect_failures = [output.hosts]

  assert {
    condition     = output.problems.duplicate_ips == ["192.168.0.211: pbs (store/vm.yaml), pbs2 (store/vm.yaml)"]
    error_message = "Two VMs on one address must be refused by the address check."
  }
}
