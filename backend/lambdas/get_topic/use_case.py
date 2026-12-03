"""Use case (application layer): One topic of the ideas forum with its comments, the oldest first.
Depends only on the core's domain and ports, never on AWS."""
from __future__ import annotations

from typing import Any

from pulse_core.application import topic_detail, topic_or_404
from pulse_core.ports import Dependencies


def get_topic(deps: Dependencies, owner: str, id: str) -> dict[str, Any]:
    return topic_detail(deps, owner, topic_or_404(deps, id))
