"""Use case (application layer): Votes to close a topic of the ideas forum (`vote` true, the default) or takes the vote back (false). With CLOSE_VOTES different people, the topic closes: the improvement was made or the bug fixed.
Depends only on the core's domain and ports, never on AWS."""
from __future__ import annotations

from typing import Any, Mapping

from pulse_core.application import now, topic_detail, topic_or_404
from pulse_core.domain.errors import ValidationError
from pulse_core.domain.forum import CLOSE_VOTES, CloseVote, voter_id
from pulse_core.domain.models import flag
from pulse_core.ports import Dependencies


def vote_close_topic(deps: Dependencies, owner: str, topic_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
    """Answers with the whole topic as it is now. Voting twice still counts once."""
    topic = topic_or_404(deps, topic_id)
    if topic.closed:
        raise ValidationError("Tópico já encerrado")
    voter, at = voter_id(topic.id, owner), now()
    if flag(payload, "vote", True):
        deps.repo.save_close_vote(CloseVote(topic.id, voter, at))
        if len({v.voter for v in deps.repo.list_close_votes(topic.id)}) >= CLOSE_VOTES:
            deps.repo.save_topic(topic.closing(at))
    else:
        deps.repo.delete_close_vote(topic.id, voter)
    return topic_detail(deps, owner, topic_or_404(deps, topic.id))
