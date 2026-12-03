"""Use case (application layer): The ideas forum's topics: state=open (default), closed or all; the latest activity first.
Depends only on the core's domain and ports, never on AWS."""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Mapping

from pulse_core.application import topic_view
from pulse_core.domain.errors import ValidationError
from pulse_core.ports import Dependencies

STATES = ("open", "closed", "all")


def list_topics(deps: Dependencies, owner: str, query: Mapping[str, str]) -> list[dict[str, Any]]:
    state = query.get("state") or "open"
    if state not in STATES:
        raise ValidationError("state: open, closed ou all")
    posts, votes = defaultdict(list), defaultdict(list)
    for post in deps.repo.list_posts():
        posts[post.topic_id].append(post)
    for vote in deps.repo.list_close_votes():
        votes[vote.topic_id].append(vote)
    rows = [topic_view(t, owner, posts[t.id], votes[t.id]) for t in deps.repo.list_topics()
            if state == "all" or (state == "closed") == t.closed]
    rows.sort(key=lambda r: r["last_activity_at"], reverse=True)
    return rows
