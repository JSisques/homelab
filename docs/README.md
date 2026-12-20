# Documentation

Everything about this homelab is documented here. If it is not in `docs/`, it does not officially exist.

## Where to find what

| Document | Read it when you want to know |
|----------|-------------------------------|
| [architecture.md](architecture/c4-context.md) | How the pieces fit together and how a change reaches the server |
| [domains.md](architecture/c4-containers.md) | Which services exist, how they are grouped, and why |
| [repository.md](operations/repository.md) | How this GitHub repository is configured |
| [ROADMAP.md](../ROADMAP.md) | What is built next, release by release |
| [open-questions.md](open-questions.md) | What is still undecided |
| [post-release-checks.md](operations/post-release-checks.md) | What to check on the server once a release is deployed |
| [post-release-checks/](operations/post-release-checks) | The checks that passed on each deployed release, one `<version>/check-list.md` per release |
| [adr/](adr/README.md) | Why each decision was made (Architecture Decision Records) |

## Documentation policy

**Every change ships with its documentation in the same pull request.** A change without documentation is incomplete and must not be merged.

| When you... | Document it in |
|-------------|----------------|
| Make or change an architectural decision | A new ADR in [`adr/`](adr/README.md) |
| Add, change, or remove a domain or service | [`domains.md`](architecture/c4-containers.md) and `docs/operations/<domain>.md` |
| Change how deployment, releases, or recovery work | [`architecture.md`](architecture/c4-context.md) |
| Change GitHub settings, CI, or branch protection | [`repository.md`](operations/repository.md) |
| Ship a change that can only be checked once a release is deployed | [`post-release-checks.md`](operations/post-release-checks.md), as commands with their expected output; once checked, move them to `post-release-checks/<version>/check-list.md` |
| Add a manual step of any kind | The document of the area it belongs to, as exact commands |
| Plan a release, or deploy one | [`ROADMAP.md`](../ROADMAP.md): add the release with its ADRs and issues when planned, remove it once deployed and checked |
| Resolve an open question | Remove it from [`open-questions.md`](open-questions.md) and link the ADR that answers it |

### Rules

- **Accepted ADRs are never edited.** To change a decision, write a new ADR that supersedes the old one and update the old one's status line only.
- **Manual steps are written as commands**, never as descriptions. If a step cannot be scripted, its exact procedure is documented.
- **Recommendations are not decisions.** An ADR that was proposed but not explicitly confirmed stays `Proposed` until it is.
- **Partly proposed ADRs.** When the proposed part is confirmed, only the status line changes. When it is rejected, a new ADR supersedes it.
- **Documentation is in English.**
- **Diagrams are Mermaid, inside the Markdown** ([ADR-0019](adr/0019-diagrams-as-code-with-mermaid.md)). A change that alters what a diagram shows updates the diagram in the same pull request. Undecided parts are labelled `proposed` or `not decided`.
