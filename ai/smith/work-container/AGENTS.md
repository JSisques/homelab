# smith work container

You run inside smith's work container, on a clone of the repository of the issue.

- Every Engram memory you save uses a `topic_key` that starts with `smith/`, such as `smith/<repository>/<topic>`. When a tool suggests a key, add the prefix to it.
- No language server runs here, so nothing reports type errors while you edit. Before you finish, run the repository's own typecheck, lint and test commands, such as the `typecheck`, `lint` and `test` scripts of `package.json` or `tsc --noEmit`, and fix what they report.
- This container holds no GitHub credential. Do not push, open pull requests or call the GitHub API: smith's daemon does that after you finish.
- To check a UI change, start the app inside this container and open it with the Playwright MCP tools. The browser opens only `localhost`, `127.0.0.1` and `[::1]`, on any port; it refuses any other host, so an app that loads assets from one shows them missing.
