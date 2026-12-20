---
title: "Post-release checks: v0.3.3"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# Post-release checks: v0.3.3

Checks of the change that shipped in v0.3.3, [#196](https://github.com/JSisques/homelab/pull/196) ([ADR-0074](../../../adr/0074-smith-commits-as-the-owner-on-conventional-branches.md)). Archived on 2026-12-03, at the owner's request, before they were run: the owner reviews them on 2026-12-04 and ticks the items that pass. The checks of the earlier releases are in [v0.3.0](../v0.3.0/check-list.md), [v0.3.1](../v0.3.1/check-list.md) and [v0.3.2](../v0.3.2/check-list.md).

To check it, the work of `agent-radar#9` and `skills#34`, first done on `smith/9` and `smith/34`, is asked for again. Their pull requests (`agent-radar#19`, `skills#35`) were closed and their branches deleted, and the same text was opened as `agent-radar#21` and `skills#37`, labelled `smith` once v0.3.3 was deployed: a closed pull request of smith still stops its issue from being taken again, which [#203](https://github.com/JSisques/homelab/issues/203) is to change.

Run every command from any machine on the LAN or the VPN. First, confirm the release is deployed:

```bash
ssh root@192.168.0.200 'pct exec 201 -- journalctl -u deploy-agent.service -n 20 -o cat'   # ends with: deploy-agent: v0.3.3 deployed
ssh root@192.168.0.200 'pct exec 201 -- cat /var/lib/deploy-agent/deployed-version'       # v0.3.3
```

## AI

### smith commits as the owner on conventional branches ([#196](https://github.com/JSisques/homelab/pull/196))

- [ ] `agent-radar#21` and `skills#37` each end in a pull request from `<type>/<n>-<slug>`, named after its first commit, that closes the issue, with the owner asked to review it:

  ```bash
  gh pr list -R JSisques/agent-radar --author 'app/jsisques-smith' --json number,headRefName,title,body --jq '.[] | "\(.number) \(.headRefName) \(.title) \(.body | split("\n")[0])"'
  gh pr list -R JSisques/skills --author 'app/jsisques-smith' --json number,headRefName,title,body --jq '.[] | "\(.number) \(.headRefName) \(.title) \(.body | split("\n")[0])"'
  # <pr> <type>/21-<slug> <type>: ... Closes #21, and <pr> <type>/37-<slug> <type>(...): ... Closes #37
  ```

- [ ] Every commit of those pull requests is authored and committed as the owner:

  ```bash
  gh api repos/JSisques/agent-radar/pulls/<pr>/commits --jq '.[] | "\(.author.login) \(.committer.login)"'   # JSisques JSisques
  gh api repos/JSisques/skills/pulls/<pr>/commits --jq '.[] | "\(.author.login) \(.committer.login)"'        # JSisques JSisques
  ```

- [ ] Once their pull requests are open, the issues are not taken again: the journal skips them with `a pull request of smith for #<n> already exists`:

  ```bash
  ssh root@192.168.0.200 'pct exec 207 -- journalctl -u smith-daemon.service --since "-1 hour" -o cat' | grep -E 'skipped JSisques/(agent-radar#21|skills#37)'
  ```

Details, with the commands: [domains/ai.md](../../../features/smith-daemon/operations.md#check-the-daemon-acceptance-criteria).
