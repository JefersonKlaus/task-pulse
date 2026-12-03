"""The ideas forum against both repositories (memory and DynamoDB format): topics and comments signed with
the author's name (the e-mail only if they chose it), and a topic that only closes when two different
people vote to close it."""
import json

import pytest

from create_post.use_case import create_post
from create_topic.use_case import create_topic
from get_topic.use_case import get_topic
from list_topics.use_case import list_topics
from pulse_core.domain.errors import NotFound, ValidationError
from pulse_core.domain.forum import Author
from vote_close_topic.use_case import vote_close_topic

from conftest import OTHER, OWNER, FakeDynamo

THIRD = "owner-c"
ME, YOU, THEY = (Author(OWNER, "Ana", "ana@example.com"), Author(OTHER, "Bruno", "bruno@example.com"),
                 Author(THIRD, "Carla", "carla@example.com"))


@pytest.fixture
def topic(deps, clock):
    return create_topic(deps, ME, {"kind": "bug", "title": "  Botão some  ", "body": "No celular."})


def test_a_topic_is_seen_by_everyone(deps, topic):
    assert topic["title"] == "Botão some" and topic["kind"] == "bug" and topic["closed_at"] is None
    for person in (OWNER, OTHER):
        [row] = list_topics(deps, person, {})
        assert row["id"] == topic["id"] and row["comments"] == 0 and row["close_votes"] == 0


def test_the_author_shows_by_name_and_the_email_only_if_chosen(deps, repo, topic):
    assert topic["author_name"] == "Ana" and topic["author_email"] == "" and topic["mine"]
    create_post(deps, YOU, topic["id"], {"body": "Aqui também", "show_email": True})
    create_post(deps, THEY, topic["id"], {"body": "Idem"})
    vote_close_topic(deps, THEY, topic["id"], {})
    detail = get_topic(deps, OWNER, topic["id"])
    assert [(p["author_name"], p["author_email"], p["mine"]) for p in detail["posts"]] == [
        ("Bruno", "bruno@example.com", False), ("Carla", "", False)]
    assert get_topic(deps, OTHER, topic["id"])["posts"][0]["mine"]
    answer = json.dumps([list_topics(deps, OWNER, {"state": "all"}), detail])
    for person in (OWNER, OTHER, THIRD):                    # the login's id never goes out
        assert person not in answer
    assert "ana@example.com" not in answer and "carla@example.com" not in answer
    stored = repr(repo.client.items if isinstance(getattr(repo, "client", None), FakeDynamo) else vars(repo))
    assert "carla@example.com" not in stored                 # not even kept when not chosen
    with pytest.raises(ValidationError, match="show_email"):
        create_post(deps, YOU, topic["id"], {"body": "x", "show_email": "sim"})


def test_comments_go_in_order(deps, topic, clock):
    clock.now = "2026-11-20T13:00"
    create_post(deps, YOU, topic["id"], {"body": "primeiro"})
    clock.now = "2026-11-20T14:00"
    detail = create_post(deps, ME, topic["id"], {"body": "segundo"})
    assert [p["body"] for p in detail["posts"]] == ["primeiro", "segundo"]
    assert detail["comments"] == 2 and detail["last_activity_at"] == "2026-11-20T14:00"
    same_minute = [create_post(deps, ME, topic["id"], {"body": str(i)})["posts"][-1]["body"] for i in range(5)]
    assert same_minute == ["0", "1", "2", "3", "4"]
    with pytest.raises(ValidationError, match="Comentário"):
        create_post(deps, ME, topic["id"], {"body": "  "})


def test_two_different_people_close_a_topic(deps, topic, clock):
    once = vote_close_topic(deps, OWNER, topic["id"], {})
    again = vote_close_topic(deps, OWNER, topic["id"], {"vote": True})       # the same person counts once
    assert once["close_votes"] == again["close_votes"] == 1 and again["voted_close"] and again["closed_at"] is None
    assert not get_topic(deps, OTHER, topic["id"])["voted_close"]
    clock.now = "2026-11-21T09:00"
    closed = vote_close_topic(deps, OTHER, topic["id"], {})
    assert closed["closed_at"] == "2026-11-21T09:00" and closed["close_votes"] == 2
    assert list_topics(deps, OWNER, {}) == []
    assert [t["id"] for t in list_topics(deps, OWNER, {"state": "closed"})] == [topic["id"]]
    with pytest.raises(ValidationError, match="encerrado"):
        create_post(deps, THEY, topic["id"], {"body": "tarde demais"})
    with pytest.raises(ValidationError, match="encerrado"):
        vote_close_topic(deps, THIRD, topic["id"], {"vote": False})


def test_a_vote_can_be_taken_back(deps, topic):
    vote_close_topic(deps, OWNER, topic["id"], {})
    back = vote_close_topic(deps, OWNER, topic["id"], {"vote": False})
    assert back["close_votes"] == 0 and not back["voted_close"]
    vote_close_topic(deps, OTHER, topic["id"], {})
    assert get_topic(deps, OWNER, topic["id"])["closed_at"] is None             # one vote: still open


def test_bad_input(deps, clock):
    with pytest.raises(ValidationError, match="Título"):
        create_topic(deps, ME, {"title": ""})
    with pytest.raises(ValidationError, match="Tipo"):
        create_topic(deps, ME, {"title": "x", "kind": "spam"})
    with pytest.raises(ValidationError, match="state"):
        list_topics(deps, OWNER, {"state": "x"})
    with pytest.raises(NotFound):
        get_topic(deps, OWNER, "missing")


def test_the_forum_over_http():
    from api_gateway import dispatch
    from memory_repository import MemoryRepository
    from pulse_core.ports import Dependencies
    deps = Dependencies(MemoryRepository())

    def call(method, path, body=None, user="u1"):
        claims = {"sub": user, "name": f"Pessoa {user}", "email": f"{user}@example.com"}
        event = {"rawPath": path, "requestContext": {"http": {"method": method}, "authorizer": {"jwt": {"claims": claims}}},
                 "headers": {"accept-language": "en"}, "body": json.dumps(body) if body else ""}
        response = dispatch(event, deps)
        return response["statusCode"], json.loads(response["body"]) if response["body"] else None

    status, topic = call("POST", "/forum/topics", {"title": "CSV", "name": "Forjado", "show_email": True})
    assert status == 200 and topic["kind"] == "idea"
    assert (topic["author_name"], topic["author_email"]) == ("Pessoa u1", "u1@example.com")   # from the token
    assert call("POST", f"/forum/topics/{topic['id']}/posts", {"body": "+1"}, user="u2")[1]["comments"] == 1
    call("POST", f"/forum/topics/{topic['id']}/close", {}, user="u1")
    status, closed = call("POST", f"/forum/topics/{topic['id']}/close", {}, user="u2")
    assert status == 200 and closed["closed_at"]
    status, error = call("POST", f"/forum/topics/{topic['id']}/posts", {"body": "x"})
    assert status == 400 and error["error"] == "Closed topic: it takes no more comments"
    assert call("GET", "/forum/topics/nope")[0] == 404
