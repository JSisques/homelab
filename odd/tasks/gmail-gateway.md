Objective: issue #292, Hermes sorts the owner's Gmail through hermes-gateway, which holds the only Gmail token and has no operation that sends (ADR-0095).
Branch: feat/gmail-gateway from origin/main b0e95de. Delivery: work-unit commits; push and PR are the owner's decision.
Test runner: pytest + ruff (ai/hermes-gateway), tofu test (platform/lxc/tests), the Squid CI job, lychee.

## Specs

- S1: "A Google OAuth app with `gmail.modify`, published for the owner's personal use (a `Testing` app gets refresh tokens that expire in 7 days); its token only in `hermes-gateway`"
- S2: "The gateway offers Hermes: read and summarize; label, archive, mark as read; move to the trash only with the owner's approval. No permanent deletion. No send or reply operation in its code"
- S3: "The decisions are recorded in ADR-0095: do not write a new ADR; update it only if the implementation changes a decision"
- S4 (L2, owner's choice): the refresh token comes from a stdlib script in the repo, run on the laptop: it opens Google's consent, receives the code on localhost and prints `HERMES_GATEWAY_GMAIL_REFRESH_TOKEN` for the .env.
- S5 (L2, owner's choice): Hermes can create user labels and put or remove them; it never touches system labels except INBOX (archive) and UNREAD (mark as read).
- S6 (L2, owner's choice): a trash plan is a list of message IDs, up to 100; the bot shows the sender and subject of each (summarized when there are many) and the plan applies to exactly those.
- AC1: "Hermes labels and archives messages through the gateway"
- AC2: "Trashing a message waits for the owner's approval"
- AC3: "A test asserts the gateway has no operation that sends or permanently deletes"

Design (L3):
- `gmail.py`: a stdlib Gmail client. Every request passes one allowlist of (method, path): GET messages, GET messages/{id}, GET labels, POST labels, POST messages/batchModify, POST messages/{id}/trash, and the token refresh. Anything else raises before any network call. Access token refreshed from the refresh token, cached until it expires. Errors never hold a token.
- MCP direct tools: `gmail_search`, `gmail_read`, `gmail_labels`, `gmail_create_label`, `gmail_label`, `gmail_archive`, `gmail_mark_read`; plan kind `gmail_trash` (tool `propose_gmail_trash_plan`). Undeclared arguments refused, as for plans.
- Secrets `HERMES_GATEWAY_GMAIL_CLIENT_ID`, `HERMES_GATEWAY_GMAIL_CLIENT_SECRET`, `HERMES_GATEWAY_GMAIL_REFRESH_TOKEN`, only in hermes-gateway. Squid allowlist of the gateway gets `gmail.googleapis.com` and `oauth2.googleapis.com`.

## Tasks

- T1 [S2, S5, AC3] inline: `gmail.py` client with the request allowlist and the no-send/no-delete test. Risk: item 2 (the guard that keeps Hermes from sending). Status: done. RED: collection failed without gmail.py; mutation dropping the allowlist check fails the 20 forbidden-request cases. GREEN: 143 passed, ruff clean (python:3.13-slim).
- T2 [S2, S5, S6, AC1, AC2] inline: MCP Gmail tools, the `gmail_trash` plan kind, wiring in `__main__.py`, tests. Status: done. FakeGoogle moved to conftest. A trash summary reads Gmail outside the gateway lock. RED: collection failed (gmail_tools missing). GREEN: 177 passed, ruff clean.
- T3 [S1, S4] inline: `hermes_gateway.authorize`, the laptop script that prints the refresh token, tests. Status: done. RED: collection failed (authorize missing). GREEN: 188 passed, ruff clean.
- T4 [S1, S3] inline: secrets (ai/lxc.yaml, .env.example, tftest), Squid allowlist and CI expectations, docs (ai.md, network.md, post-release checks), full checks, verifier (item 2), commits. Status: pending.

## Log

- L1 (user): "Tenemos que hacer esta issue https://github.com/JSisques/homelab/issues/292"
- L2 (user choices): refresh token "Script en el repo (Recomendado)"; labels "Poner/quitar y crear nuevas (Recomendado)"; trash "Lista de IDs, hasta 100 (Recomendado)".
