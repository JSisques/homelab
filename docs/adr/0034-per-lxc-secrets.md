---
title: "ADR-0034: Each LXC receives only the secrets it declares"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0034: Each LXC receives only the secrets it declares

- **Status:** Accepted
- **Date:** 2026-11-28
- **Extends:** [ADR-0006](0006-secrets-management.md), deciding how secrets reach the LXC that uses them

## Decision

Every LXC lists the `.env` keys it needs in its domain inventory ([ADR-0025](0025-lxc-definitions-in-domain-inventories.md)), as the `secrets` host variable:

```yaml
# ai/lxc.yaml
all:
  hosts:
    hermes:
      vmid: 2NN
      ip: 192.168.0.2NN
      secrets:
        - HERMES_GITHUB_APP_KEY
        - HERMES_NOTIFY_BOT_TOKEN
```

- The deploy agent writes **only those keys**, read from the `.env`, into a file on that LXC with mode `0600`.
- No other key leaves the `control` LXC.
- A CI test checks that every declared key exists in `.env.example`.

## Context

[ADR-0006](0006-secrets-management.md) keeps every secret in one `.env` on the `control` LXC, but does not say how a secret reaches the LXC that uses it.

If every LXC received the whole `.env`, a compromised container would get every secret in the homelab. Hermes processes text from public repositories ([ADR-0032](0032-hermes-network-egress.md)), and would then hold the approval bot token, the AWS credentials of the state bucket ([ADR-0018](0018-state-bucket-on-aws-s3.md)), and the state passphrase ([ADR-0007](0007-encrypted-remote-state.md)).

## Consequences

- A compromised LXC leaks only its own secrets.
- Which LXC holds which secret is in Git, and changes through a reviewed pull request.
- A new secret has to be added to the `.env`, to `.env.example`, and to the inventory of every LXC that uses it.
- A secret missing from the inventory never reaches its LXC, so the service fails on start and the mistake shows at once.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| The whole `.env` on every LXC | One compromised LXC exposes every secret |
| One `.env` file per LXC | Several copies to back up by hand ([ADR-0006](0006-secrets-management.md)) |
| A secrets manager such as Vault | Another service to run and back up for a homelab with a single owner |
