# ADR-0095: Hermes acts on Gmail and the NAS only through gateways in an LXC of their own, with plans the owner approves on the gateways' bot

- **Status:** Accepted
- **Date:** 2026-12-13

## Decision

| What | Decision |
|------|----------|
| Placement | One LXC `hermes-gateway` in `ai`: CT `213`, `192.168.0.213`, 1 core, 512 MiB, 8 GB. It runs the Gmail gateway and the NAS gateway |
| What only it holds | The Gmail OAuth token, and write access to the NAS |
| Who reaches it | Only `hermes`, and Prometheus |
| Approvals | By a Telegram bot of the gateways, not Hermes's: the gateway sends the plan to the owner, the owner approves or rejects it there, and only then does the gateway carry it out. Hermes never relays an approval |

**Gmail.** Hermes asks the gateway; the gateway offers only these operations:

| Operation | Allowed |
|-----------|---------|
| Read and summarize | Yes |
| Label, archive, mark as read | Yes |
| Move to the trash | Only with the owner's approval |
| Delete for good | No |
| Send or reply | No: the operation does not exist in the gateway |

**NAS.**

| Action | How |
|--------|-----|
| Read files | Hermes mounts the NAS read-only, over an NFS export limited to its address |
| Analyze and propose | Hermes, freely |
| Move and rename | A plan by batches, carried out by the gateway once the owner approves it |
| Delete | Like a move, always to the QNAP's network recycle bin |
| The Proxmox Backup Server share and the USB disk | Neither mounted nor reachable by Hermes or the gateway |

Hermes can change the NAS only once its snapshots work ([ADR-0093](0093-nas-backup-with-snapshots-and-a-usb-copy.md)).

**Log and monitoring.** Every plan proposed, approved, rejected and carried out, with its result, goes to Loki. An alert fires when a carried-out plan fails, and a heartbeat as Hermes's ([ADR-0094](0094-hermes-personal-assistant.md)) shows the gateway alive. Both are on the `Hermes` dashboard.

## Context

Labeling, archiving or trashing a message needs the scope `gmail.modify`, which Google describes as "Read, compose, and send emails". No Gmail scope allows changing messages without sending ([Gmail API scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)). Hermes Agent's Google Workspace skill keeps its token in Hermes's own home. Given to Hermes, the token would let a fooled model send email as the owner, and the network cannot tell sending from reading: both go to `gmail.googleapis.com`.

The limits therefore live in code outside the agent, as smith's do ([ADR-0058](0058-smith-agent-daemon-and-work-container.md)). In the `hermes` LXC they would be within reach of whatever compromised Hermes. An approval relayed by Hermes could be forged by Hermes.

A Google OAuth app in "Testing" gets refresh tokens that expire in 7 days ([OAuth 2.0](https://developers.google.com/identity/protocols/oauth2)), so the gateway's app is published for the owner's personal use.

Approving file by file would be unbearable on a NAS of several TB, so plans go by batches. Snapshots and the recycle bin undo a plan approved by mistake. Whether the recycle bin is on in each share is checked by the owner in the QNAP's panel.

## Consequences

- An email or a page that fools Hermes cannot send email, delete for good, or change a file without the owner seeing the plan.
- The owner has two chats: Hermes's, to talk, and the gateways', only to approve.
- Two more services to maintain, and an OAuth app to keep published.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| The Gmail token in Hermes, limited by its instructions | `gmail.modify` sends, and instructions can be overridden by an email |
| Blocking sending at the proxy | Reading and sending use the same host |
| The gateways in the `hermes` LXC | A compromised Hermes would reach their tokens |
| Approvals in Hermes's chat | Hermes could forge them |
| Hermes writing to the NAS directly | A fooled model could delete the owner's files |
| Approval per file | Unbearable on several TB |
