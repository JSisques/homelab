---
title: "Post-release checks: v0.3.1"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# Post-release checks: v0.3.1

Checks that needed Engram's Let's Encrypt certificate, run on the server on 2026-12-03 and archived when they left the live list. On the v0.3.0 deploy, Traefik's DNS-01 challenge timed out: the LAN answers every outgoing DNS query on port 53 itself, so Traefik never saw its TXT record on Cloudflare's servers. [#190](https://github.com/JSisques/homelab/pull/190), released in v0.3.1, skips that local check and waits 30 seconds instead; the certificate was issued on the v0.3.1 run that reached the `engram` LXC, although that run, like v0.3.0's, then failed on the `smith` LXC ([v0.3.2](../v0.3.2/check-list.md)). The other checks of the changes that shipped in v0.3.0 are in [v0.3.0](../v0.3.0/check-list.md). Every ticked item passed.

Run every command from any machine on the LAN or the VPN.

## AI

### Engram LXC ([#147](https://github.com/JSisques/homelab/issues/147))

- [x] From the LAN, Engram Cloud answers with a valid Let's Encrypt certificate (`C=US, O=Let's Encrypt, CN=YR1`, valid until 2027-03-03):

  ```bash
  curl -v https://engram.homelab.jsisques.net/health 2>&1 | grep -E 'issuer|SSL certificate verify|"status"'
  # issuer: C=US; O=Let's Encrypt; ..., SSL certificate verify ok, {"service":"engram-cloud","status":"ok"}
  ```

- [x] smith's token pulls `skills` with `200` and `homelab` with `403`, over HTTPS:

  ```bash
  smith_token='egc_live_...'
  for project in skills homelab; do
    curl -s -o /dev/null -w "$project %{http_code}\n" -H "Authorization: Bearer $smith_token" "https://engram.homelab.jsisques.net/sync/pull?project=$project"
  done
  # skills 200, homelab 403
  ```

Details, with the commands: [domains/ai.md](../../ai.md#check-the-acceptance-criteria).

### gentle-ai in the smith work container ([#157](https://github.com/JSisques/homelab/issues/157))

- [x] A memory the orchestrator saves in an `opencode run` reaches `skills`, attributed to smith, with a `smith/` `topic_key`: `smith/skills/work-container-check`, in a chunk `created_by` `smith`. The entrypoint still printed `Engram autosync did not push the memories of skills (running)`, although the memory had reached Engram Cloud. The memories of the two runs before the certificate (`agent-radar#9`, `skills#34`) were lost.

Details, with the commands: [domains/ai.md](../../../features/smith-daemon/operations.md#check-the-work-container-acceptance-criteria).

## Monitoring

### Probes of Engram, AdGuard Home, the egress proxy and smith ([#155](https://github.com/JSisques/homelab/issues/155))

- [x] `https://engram.homelab.jsisques.net/health` has `probe_success` `1`.
- [x] Engram's certificate has more than 14 days left (`90`), and `CertificateExpiringSoon` is `ok inactive`:

  ```bash
  curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=(probe_ssl_earliest_cert_expiry{module="http_2xx"} - time()) / 86400' | jq -r '.data.result[] | "\(.metric.instance) \(.value[1])"'
  # https://engram.homelab.jsisques.net/health, a number of days above 14
  ```

Details, with the commands: [domains/monitoring.md](../../observability.md#check-the-release-3-probes-acceptance-criteria).
