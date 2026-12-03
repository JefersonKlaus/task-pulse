"""The ideas forum: topics (an improvement or a bug), their comments and the votes to close them.

Everyone who uses the system sees the same forum: a place to help each other and to improve the tool.
Each topic and comment shows its author's name (from the login); the e-mail only when the author chose
to show it. The login's id is kept (`author_id`) but never sent out. A vote to close keeps only `voter`,
a hash of the topic and the person: enough to count each person once (and to tell them they already
voted). A topic closes when CLOSE_VOTES different people vote to close it: it means the
improvement was made or the bug was fixed. A closed topic takes no more comments nor votes.
"""
from __future__ import annotations

import hashlib
import time
import uuid
from dataclasses import dataclass, replace
from typing import Any, Mapping, Optional

from .errors import ValidationError
from .models import flag, new_id, text

IDEA, BUG = "idea", "bug"
KINDS = (IDEA, BUG)
CLOSE_VOTES = 2                 # different people needed to close a topic
MAX_TOPICS = 2_000
MAX_POSTS = 500                 # comments in one topic


_last_ns = 0


def ordered_id() -> str:
    """A new id that sorts in the order things were created (moments only go to the minute). The clock
    can repeat a value (Windows ticks coarsely): within a process, each id still comes after the last."""
    global _last_ns
    _last_ns = max(_last_ns + 1, time.time_ns())
    return f"{_last_ns:016x}{uuid.uuid4().hex[:16]}"


@dataclass(frozen=True)
class Author:
    """Who is writing, from the login token (never from what the browser sends)."""
    id: str
    name: str
    email: str


def _signature(payload: Mapping[str, Any], author: Author) -> dict[str, str]:
    """What a topic or comment keeps of its author: the e-mail only with `show_email` true."""
    return {"author_id": author.id, "author_name": author.name[:100],
            "author_email": author.email if flag(payload, "show_email") else ""}


def voter_id(topic_id: str, owner: str) -> str:
    """Who voted, as a value nobody can read back: the same person has a different one in each topic."""
    return hashlib.sha256(f"forum-vote:{topic_id}:{owner}".encode()).hexdigest()


@dataclass(frozen=True)
class Topic:
    id: str
    kind: str
    title: str
    body: str
    created_at: str
    closed_at: Optional[str] = None
    author_id: str = ""
    author_name: str = ""
    author_email: str = ""                  # "" unless the author chose to show it

    @property
    def closed(self) -> bool:
        return self.closed_at is not None

    @classmethod
    def from_input(cls, payload: Mapping[str, Any], now: str, author: Author) -> "Topic":
        kind = payload.get("kind") or IDEA
        if kind not in KINDS:
            raise ValidationError("Tipo inválido")
        return cls(new_id(), kind, text(payload, "title", "Título", max_length=150, required=True),
                   text(payload, "body", "Texto", max_length=4000), now, **_signature(payload, author))

    def closing(self, now: str) -> "Topic":
        return self if self.closed else replace(self, closed_at=now)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "kind": self.kind, "title": self.title, "body": self.body,
                "created_at": self.created_at, "closed_at": self.closed_at, "author_id": self.author_id,
                "author_name": self.author_name, "author_email": self.author_email}

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Topic":
        return cls(d["id"], d.get("kind", IDEA), d["title"], d.get("body", ""), d["created_at"], d.get("closed_at"),
                   d.get("author_id", ""), d.get("author_name", ""), d.get("author_email", ""))


@dataclass(frozen=True)
class Post:
    """A comment on a topic."""
    id: str
    topic_id: str
    body: str
    created_at: str
    author_id: str = ""
    author_name: str = ""
    author_email: str = ""

    @classmethod
    def from_input(cls, payload: Mapping[str, Any], topic_id: str, now: str, author: Author) -> "Post":
        return cls(ordered_id(), topic_id, text(payload, "body", "Comentário", max_length=2000, required=True), now,
                   **_signature(payload, author))

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "topic_id": self.topic_id, "body": self.body, "created_at": self.created_at,
                "author_id": self.author_id, "author_name": self.author_name, "author_email": self.author_email}

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Post":
        return cls(d["id"], d["topic_id"], d["body"], d["created_at"], d.get("author_id", ""),
                   d.get("author_name", ""), d.get("author_email", ""))


@dataclass(frozen=True)
class CloseVote:
    topic_id: str
    voter: str                  # voter_id(topic, person): never the person's id
    at: str

    def to_dict(self) -> dict[str, Any]:
        return {"topic_id": self.topic_id, "voter": self.voter, "at": self.at}

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "CloseVote":
        return cls(d["topic_id"], d["voter"], d["at"])
