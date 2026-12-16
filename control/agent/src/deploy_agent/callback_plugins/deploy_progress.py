"""Ansible callback that publishes the state of each LXC of the running playbook to the
deploy agent's progress (ADR-0088).

The agent enables it for platform/host/host.yaml, platform/base.yaml, platform/services.yaml
and storage/pbs/pbs.yaml, with the environment progress.ansible_env sets. It only publishes: the
output stays that of Ansible's default callback, and a playbook run outside a deploy, or
a progress that cannot be written, runs as it would without it. Ansible turns an error in a
method into a warning, but stops the playbook when a plugin cannot be loaded, so a missing
agent's code only turns the callback off, with a warning during a deploy.
"""

import os

from ansible.plugins.callback import CallbackBase

try:
    from deploy_agent import progress
except ImportError:
    progress = None

DOCUMENTATION = """
name: deploy_progress
type: notification
short_description: Publish the state of each LXC to the deploy agent's progress
description:
  - Writes deploy-progress.prom with the state of each host of the running playbook.
  - Enabled by the deploy agent; does nothing without its DEPLOY_PROGRESS_* variables.
"""


class CallbackModule(CallbackBase):
    CALLBACK_VERSION = 2.0
    CALLBACK_TYPE = "notification"
    CALLBACK_NAME = "deploy_progress"
    CALLBACK_NEEDS_ENABLED = True

    def __init__(self):
        super().__init__()
        self._hosts = None
        if progress is None:
            # Said only during a deploy, which sets the state directory.
            if os.environ.get("DEPLOY_PROGRESS_STATE_DIR"):
                self._display.warning(
                    "deploy_progress: cannot import the deploy agent's code, "
                    "so the LXC of this playbook are not published"
                )
            return
        settings = progress.settings_from(os.environ)
        if settings is not None:
            state_dir, textfile_dir, version = settings
            self._hosts = progress.HostStates(
                lambda states: progress.hosts(state_dir, textfile_dir, version, states)
            )

    def v2_playbook_on_play_start(self, play):
        if self._hosts is None:
            return
        inventory = play.get_variable_manager()._inventory
        # The implicit localhost of a play that reads the repository is not an LXC.
        self._hosts.play(host.name for host in inventory.get_hosts(play.hosts) if not host.implicit)

    def v2_runner_on_start(self, host, task):
        if self._hosts is not None:
            self._hosts.started(host.name)

    def v2_runner_on_ok(self, result):
        if self._hosts is not None and progress.DONE_TAG in result._task.tags:
            self._hosts.done(result._host.name)

    def v2_runner_on_failed(self, result, ignore_errors=False):
        if self._hosts is not None:
            self._hosts.failed(result._host.name, ignored=ignore_errors)

    def v2_runner_on_unreachable(self, result):
        if self._hosts is not None:
            self._hosts.unreachable(result._host.name)

    def v2_playbook_on_stats(self, stats):
        if self._hosts is None:
            return
        failed = {}
        for host in stats.processed:
            summary = stats.summarize(host)
            failed[host] = bool(summary["failures"] or summary["unreachable"])
        self._hosts.finished(failed)
