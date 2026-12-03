"""smith's heartbeat (ADR-0072): the modification time of a file in the state
directory, moved forward after every poll and every minute while a run lasts.

The daemon cannot write the textfile directory of Alloy, which only root can
(ADR-0049), so smith-heartbeat.timer, as root, publishes the file's time as
the metric smith_heartbeat_timestamp_seconds. SmithHeartbeatStale fires when
it is older than 15 minutes: the daemon stopped, hangs, or cannot reach
GitHub.
"""

import logging
from pathlib import Path

log = logging.getLogger("smith_daemon")


class Heartbeat:
    def __init__(self, path: Path) -> None:
        self._path = path

    def beat(self) -> None:
        # A heartbeat that cannot be written must not stop the work: the
        # alert reports it once the file ages.
        try:
            self._path.touch()
        except OSError as error:
            log.warning("cannot write the heartbeat %s: %s", self._path, error)
