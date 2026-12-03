"""Use case (application layer): Comments on a topic of the ideas forum (`body`), anonymously. A closed topic takes no more comments.
Depends only on the core's domain and ports, never on AWS."""
from __future__ import annotations

from typing import Any, Mapping

from pulse_core.application import now, topic_detail, topic_or_404
from pulse_core.domain.errors import ValidationError
from pulse_core.domain.forum import MAX_POSTS, Author, Post
from pulse_core.ports import Dependencies


def create_post(deps: Dependencies, author: Author, topic_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
    """Answers with the whole topic, the new comment included."""
    topic = topic_or_404(deps, topic_id)
    if topic.closed:
        raise ValidationError("Tópico encerrado: não aceita mais comentários")
    post = Post.from_input(payload, topic.id, now(), author)
    if len(deps.repo.list_posts(topic.id)) >= MAX_POSTS:
        raise ValidationError(f"Limite de {MAX_POSTS} comentários por tópico")
    deps.repo.save_post(post)
    return topic_detail(deps, author.id, topic_or_404(deps, topic.id))
