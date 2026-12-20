---
title: "ADR-0075: The DNS-01 challenge waits for Cloudflare instead of checking the TXT record from the LAN"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0075: The DNS-01 challenge waits for Cloudflare instead of checking the TXT record from the LAN

- **Status:** Accepted. Amends [ADR-0056](0056-internal-domain-and-tls.md)
- **Date:** 2026-12-03

## Decision

A Traefik that gets a Let's Encrypt certificate with the DNS-01 challenge does not check, from the LAN, that the TXT record of the challenge is published before it asks Let's Encrypt to validate it. It waits 30 seconds after Cloudflare accepts the record, then asks:

```yaml
dnsChallenge:
  provider: cloudflare
  propagation:
    delayBeforeChecks: 30s
    disableChecks: true
```

Let's Encrypt still checks the record itself, from the internet, before it issues the certificate. The resolvers Traefik uses to find the zone stay `1.1.1.1` and `9.9.9.9`. It applies to the Traefik of the `engram` LXC ([`ai/engram/traefik/traefik.yaml`](../../ai/engram/traefik/traefik.yaml)) and to any later Traefik of the homelab with a DNS-01 certificate.

## Context

On the v0.3.0 deploy, Traefik got no certificate for `engram.homelab.jsisques.net`:

```text
dns01: time limit exceeded: last error: authoritative nameservers: NS andronicus.ns.cloudflare.com.:53 did not return the expected TXT record
```

The LAN answers every outgoing DNS query on port 53 itself: a query to `192.0.2.53`, an address that does not exist, is answered `REFUSED`; the answer "from" Cloudflare's authoritative server has `ra` and no `aa`, and lacks the record, which DNS-over-HTTPS shows. The router also answers `REFUSED` for `example.com`. Traefik's check before validation asks Cloudflare's servers directly, so it could never pass from the LAN. A Traefik run against Let's Encrypt staging from the `engram` LXC with the check off got its certificate in about 50 seconds; [#190](https://github.com/JSisques/homelab/pull/190), released in v0.3.1, did the same in production.

## Consequences

- A record Cloudflare is slow to publish makes Let's Encrypt's validation fail instead of Traefik waiting longer. Traefik retries on its next renewal check, and `CertificateExpiringSoon` warns 14 days before an expiry.
- A failed validation counts against Let's Encrypt's rate limits; a certificate is renewed every 60 days, so a few failures are far below them.
- Who intercepts port 53, the router or the provider, is not known. Nothing else of the homelab depends on reaching a public resolver from the LAN on port 53: AdGuard Home's upstreams are not plain DNS.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Turning off the interception on the router | Not known to be the router's; and a change outside Git that a router reset undoes |
| Checking the record through DNS-over-HTTPS | Traefik's lego has no such option for the propagation check |
| A longer `delayBeforeChecks` with the check on | The check itself is what fails, however long it waits |
