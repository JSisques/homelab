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
- T4 [S1, S3] inline: secrets (ai/lxc.yaml, .env.example, tftest), Squid allowlist and CI expectations, docs (ai.md, network.md, post-release checks), full checks, verifier (item 2), commits. Status: done. tofu test 44/44 passed after the owner added the three keys to the example env file; lychee offline 0 errors (worker); Squid CI job not emulated, runs in CI.

## Log

- L1 (user): "Tenemos que hacer esta issue https://github.com/JSisques/homelab/issues/292"
- L2 (user choices): refresh token "Script en el repo (Recomendado)"; labels "Poner/quitar y crear nuevas (Recomendado)"; trash "Lista de IDs, hasta 100 (Recomendado)".
- L3 (verifier, item 2): S1-S5, AC1-AC3 met (68 adversarial MCP calls reached only GET messages, GET messages/{id}, POST labels, POST batchModify; nothing sent, drafted, deleted or trashed without the owner's press). B1: a trash plan of long headers exceeded Telegram's 4096 characters, so the owner never saw it. Advisories: A1 broken HTTP answers (IncompleteRead, LineTooLong, ValueError) escaped as dropped connections; A2 a trash plan runs under the gateway lock, one request at a time (kept: it is what makes a plan carried out once; a hung Gmail can delay the heartbeat); A3 a failed plan's result could also exceed 4096; A4 a non-string token error was echoed; A5 docs said the script opens the consent page, and max_results true passed as 1.
- L4 (fix): B1 lines cut at 150 and senders at 60, so a plan is at most about 3,600 characters; A1 GmailError for HTTPException and ValueError, a non-numeric expires_in falls back to an hour; A3 a failed trash plan names its first 5 failures and counts the rest; A4 only a string error code is shown; A5 docs corrected, bool refused as max_results. RED: 8 new tests failed (verifier's probes included); GREEN: 212 passed, ruff clean. The example env file at the repo root is blocked to agents by the safety policy: the owner adds the three keys (T4).
- L5 (native review): assess high (item 2 escalated), lenses risk and reliability, approved and acknowledged (lineage review-47113339a448dcbe, authority burned) on b0e95de..7e33218. Non-blocking follow-ups: R3-001 a trash proposal reads up to 100 messages from Gmail before the waiting and daily caps refuse it, so a looping Hermes can cause Gmail read traffic; R3-002 the direct tool handlers count messages after gmail.py validates them, safe but order-dependent. Next: push and PR are the owner's decision.
- L6 (verifier recheck, item 2): items 2-4 met (25 forbidden raw requests and 128 adversarial MCP calls refused with no network call; no secret in any error; tofu 44/44; 212 passed). B2: a failed trash plan's edited message could pass 4096 (4118 on a proxy failure, 4228 on a 429), leaving the buttons. A6: Telegram may count UTF-16 units, so emoji headers could pass the limit. Fix: every text the bot sends or edits is cut to 4096 UTF-16 units, and a trash summary lists fewer messages (counting the rest) to stay within 3500 units. RED: the verifier's two cases and an emoji case failed; GREEN: 215 passed, ruff clean.
- L7 (verifier recheck of faf4038, item 2): items 1-4, S6, AC2, AC3 met, no blockers (every sent or edited text at most 4096 UTF-16 units with no split pair; header and counts account for every message; guard files unchanged; 215 passed). A7: a lone UTF-16 half in a header made utf16_length raise, so the proposal got no reply; fixed with surrogatepass (RED: new test failed; GREEN: 216 passed, ruff clean). A8 latent: _fit would cut a future kind's summary over about 4000 units.
