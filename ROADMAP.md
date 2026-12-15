# Roadmap

What the homelab builds next, in order. Each release adds what [ADR-0012](docs/decisions/0012-rollout-order.md) allows: one step, verified before the next starts. The decisions behind each step are in its ADRs; what is still undecided is in [open questions](docs/open-questions.md).

When a release is planned, add it here with its ADRs and issues. When it is deployed and its [post-release checks](docs/post-release-checks.md) pass, remove it from here.

## Release 4: the rest of `network`

Built and waiting to be released: Tailscale, the admin WireGuard VPN, the shared Traefik with homepage, and DNS while the host is down ([ADR-0081](docs/decisions/0081-release-4-builds-the-rest-of-network.md)).

## Release 5: the backups, then Hermes

Decided by [ADR-0090](docs/decisions/0090-release-5-builds-backups-and-hermes.md). Built in this order:

| Order | Piece | ADR | Issues |
|-------|-------|-----|--------|
| 1 | VMs in OpenTofu, and Proxmox Backup Server, the first VM, with its datastore on the NAS | [ADR-0092](docs/decisions/0092-proxmox-backup-server-vm.md) | [#284](https://github.com/JSisques/homelab/issues/284), [#285](https://github.com/JSisques/homelab/issues/285) |
| 2 | The backups of service data: daily, to Proxmox Backup Server and to S3, encrypted, with restore tests | [ADR-0091](docs/decisions/0091-service-data-backups.md) | [#286](https://github.com/JSisques/homelab/issues/286), [#294](https://github.com/JSisques/homelab/issues/294) |
| 3 | The NAS backup: QNAP snapshots, and a copy of the irreplaceable folders to a USB disk | [ADR-0093](docs/decisions/0093-nas-backup-with-snapshots-and-a-usb-copy.md) | [#287](https://github.com/JSisques/homelab/issues/287) |
| 4 | Hermes, the personal assistant, over Telegram, with its memory and its confined code and browsing | [ADR-0094](docs/decisions/0094-hermes-personal-assistant.md) | [#288](https://github.com/JSisques/homelab/issues/288) to [#290](https://github.com/JSisques/homelab/issues/290) |
| 5 | The gateways through which Hermes sorts Gmail and cleans up the NAS, with plans the owner approves | [ADR-0095](docs/decisions/0095-hermes-gateways-for-gmail-and-the-nas.md) | [#291](https://github.com/JSisques/homelab/issues/291) to [#293](https://github.com/JSisques/homelab/issues/293) |

The NAS volume belongs to no storage pool, which points to a static volume without snapshots ([ADR-0093](docs/decisions/0093-nas-backup-with-snapshots-and-a-usb-copy.md)). Hermes cannot change the NAS ([#293](https://github.com/JSisques/homelab/issues/293)) until snapshots work ([#287](https://github.com/JSisques/homelab/issues/287)).

## Release 6: Home Assistant

Home Assistant, and Hermes as its assistant. Not designed yet: its domain and how it runs are an [open question](docs/open-questions.md).

## Later

Ideas left for after release 6, none of them decided:

| Idea | Why it waits |
|------|--------------|
| The order of the remaining domains (`tools`, `media`, `automation`, `games`, `rustfs` in `storage`) | Not discussed yet ([open questions](docs/open-questions.md)) |
| A copy of the NAS outside the house | The owner declined its cost for now ([ADR-0093](docs/decisions/0093-nas-backup-with-snapshots-and-a-usb-copy.md)) |
| A larger USB disk for the NAS copy | Bought when the disk passes 85% |
| More memory for the host | Only if the real use after release 5 leaves too little margin |
| Hermes over WhatsApp | Needs a public URL, which [ADR-0010](docs/decisions/0010-vpn-only-access.md) rules out |
| A web interface for Hermes | Telegram covers what release 5 needs ([ADR-0094](docs/decisions/0094-hermes-personal-assistant.md)) |
