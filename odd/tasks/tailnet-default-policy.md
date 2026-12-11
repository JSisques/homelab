# Document the default tailnet policy before the first deploy (#254)

Objective: `docs/domains/network.md` tells the owner to check the tailnet policy is the default one before the first deploy that adds `tailscale_acl`, so the apply does not stop on a 412. Branch: `docs/tailnet-default-policy` (from `origin/main` d5be180), worktree `homelab-worktrees/tailnet-default-policy`. Delivery: `ask-on-risk`. Test runner: none (passive docs); lychee `--offline` for links, structural readback.

## Specs

Quoted verbatim from issue #254 "Document the default tailnet policy before the first deploy".

- S1: "A step in the \"Create the OAuth client\" section of `docs/domains/network.md`, before the deploy: check that the tailnet policy is the default one, and reset it in the admin console if it is not (or import it with `tofu import`)"
- S2: "Keep `overwrite_existing_content` unset in `tailscale.tf`: failing is the safe default"
- S3 (acceptance): "`docs/domains/network.md` lists the step before the first deploy, with the 412 error text"
- S4 (acceptance, post-release): "The first deploy of the release that adds `tailscale_acl` applies without a 412"
- S5 (definition of done): "Documentation updated in the same PR, as the [documentation policy](https://github.com/JSisques/homelab/blob/main/docs/README.md#documentation-policy) requires"

Facts used (provider `tailscale/tailscale` 0.30.0, `tailscale/resource_acl.go`, `docs/resources/acl.md`):
- Create sends ETag `ts-default` unless `overwrite_existing_content` is true; on 412 it fails with summary `Overwrite Protected` and detail `You are trying to overwrite a non-default policy. Please import the ACL first or set overwrite_existing_content = true.`
- Import: "ID doesn't matter" (`terraform import tailscale_acl.sample_acl acl`). Here the address is `tailscale_acl.policy` (`tailscale.tf:7`), single root module, S3 state with enforced `TF_ENCRYPTION`.
- Tailscale admin console: delete the policy file contents and select "Reset to default" (tailscale.com/kb/1192/acl-examples).

Assumptions:
- A1: importing records the current policy in state; the next apply then overwrites it with `network/tailscale/policy.json` (Update sends no ETag). Both routes end with Git's policy, as `### Git wins` already describes.
- A2: S4 can only be checked after the release; it is not a pre-merge check.

## Tasks

| ID | S# | Files | Risk | Route | Status | Commit |
|----|----|-------|------|-------|--------|--------|
| T1 | S1, S2, S3, S5 | `docs/domains/network.md` | none (passive docs) | delegated (full delegation mode) | done | 0fc1c7b (amended into the commit that holds it) |

## Log

- L1 (2026-12-11) Original request: "en un worktree https://github.com/JSisques/homelab/issues/254" (full delegation mode); the requirements are the issue body quoted in Specs.
- L2 Explorer: section at `docs/domains/network.md:219-224`; `overwrite_existing_content` is set nowhere (S2 holds with no change); no Makefile; CHANGELOG is release-please owned; CI docs check is lychee `--offline --include-fragments`.
- L3 T1 gate: diff only `docs/domains/network.md` (+10, step 3 at L225-234); `.env` form reused from `docs/domains/platform.md:383`; lychee offline: 0 errors (exit 0). S4 stays pending until the release deploy.
