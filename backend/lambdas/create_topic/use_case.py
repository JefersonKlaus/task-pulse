"""Use case (application layer): Opens a topic in the ideas forum (`kind` idea or bug, `title`, `body`). Anonymous: who opened it is not kept.
Depends only on the core's domain and ports, never on AWS."""
from __future__ import annotations

from typing import Any, Mapping

from pulse_core.application import now, topic_view
from pulse_core.domain.errors import ValidationError
from pulse_core.domain.forum import MAX_TOPICS, Author, Topic
from pulse_core.ports import Dependencies


def create_topic(deps: Dependencies, author: Author, payload: Mapping[str, Any]) -> dict[str, Any]:
    topic = Topic.from_input(payload, now(), author)
    if len(deps.repo.list_topics()) >= MAX_TOPICS:
        raise ValidationError(f"Limite de {MAX_TOPICS} tópicos")
    deps.repo.save_topic(topic)
    return topic_view(topic, author.id, [], [])
