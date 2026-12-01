# smith work container

You run inside smith's work container, on a clone of the repository of the issue.

- Every Engram memory you save uses a `topic_key` that starts with `smith/`, such as `smith/<repository>/<topic>`. When a tool suggests a key, add the prefix to it.
- This container holds no GitHub credential. Do not push, open pull requests or call the GitHub API: smith's daemon does that after you finish.
