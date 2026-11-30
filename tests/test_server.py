import pytest
from mcp import Client

from issue_triage_mcp import Settings, build_server
from issue_triage_mcp.github import GitHubError
from tests.conftest import LABELS, data, error

pytestmark = pytest.mark.anyio


def fail_once(real):
    """Wrap a GitHub method so its first call raises and later calls go through."""
    calls = []

    def wrapper(*args, **kwargs):
        calls.append(args)
        if len(calls) == 1:
            raise GitHubError("GitHub returned 502: bad gateway")
        return real(*args, **kwargs)

    return wrapper


# --- what the client sees ---


async def test_tools_are_listed_with_descriptions_and_hints(github):
    async with Client(build_server(github, Settings(repo="octo/demo"))) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}

    assert set(tools) == {
        "server_status",
        "list_labels",
        "get_issue",
        "search_issues",
        "apply_labels",
        "post_comment",
    }
    for tool in tools.values():
        assert len(tool.description) > 40
    assert tools["get_issue"].annotations.read_only_hint is True
    assert tools["post_comment"].annotations.read_only_hint is False


async def test_status_reports_dry_run_by_default(call):
    status = data(await call("server_status"))
    assert status["repo"] == "octo/demo"
    assert status["dry_run"] is True
    assert status["writes_limited_to_issue"] is None


# --- read tools ---


async def test_get_issue_returns_the_issue(call):
    issue = data(await call("get_issue", {"number": 7}))
    assert issue["title"] == "App crashes on large file upload"
    assert issue["state"] == "open"


async def test_missing_issue_is_an_error_result_not_a_crash(call):
    assert "404" in error(await call("get_issue", {"number": 999}))


async def test_issue_number_below_one_is_rejected_by_the_schema(call):
    assert "greater than or equal to 1" in error(await call("get_issue", {"number": 0}))


async def test_search_finds_matching_issues(call):
    found = data(await call("search_issues", {"query": "crash large"}))
    assert [issue["number"] for issue in found] == [1, 7]


async def test_search_respects_the_limit(call):
    found = data(await call("search_issues", {"query": "crash", "limit": 1}))
    assert len(found) == 1


async def test_blank_query_is_rejected(call):
    assert "query is empty" in error(await call("search_issues", {"query": "   "}))


async def test_search_limit_above_ten_is_rejected_by_the_schema(call):
    result = await call("search_issues", {"query": "crash", "limit": 50})
    assert "less than or equal to 10" in error(result)


async def test_list_labels_returns_repo_labels(call):
    assert data(await call("list_labels")) == LABELS


async def test_allowlist_narrows_the_labels(call):
    labels = data(await call("list_labels", allowed_labels=("bug", "question", "not-in-repo")))
    assert labels == ["bug", "question"]


# --- write tools: dry run ---


async def test_dry_run_labels_change_nothing(call, github):
    result = data(await call("apply_labels", {"issue_number": 7, "labels": ["bug"]}))
    assert result["dry_run"] is True
    assert "dry run" in result["message"]
    assert github.issues[7].labels == []


async def test_dry_run_comment_posts_nothing(call, github):
    result = data(await call("post_comment", {"issue_number": 7, "body": "Thanks!"}))
    assert result["dry_run"] is True
    assert github.comments == {}


async def test_dry_run_still_validates(call):
    result = await call("apply_labels", {"issue_number": 999, "labels": ["bug"]})
    assert "404" in error(result)


# --- write tools: real writes ---


async def test_labels_are_applied_when_writes_are_on(call, github):
    args = {"issue_number": 7, "labels": ["bug", "priority: high"]}
    result = data(await call("apply_labels", args, write=True))
    assert result["message"] == "labels applied"
    assert github.issues[7].labels == ["bug", "priority: high"]


async def test_label_not_in_repo_is_rejected(call, github):
    args = {"issue_number": 7, "labels": ["bug", "wontfix"]}
    message = error(await call("apply_labels", args, write=True))
    assert "['wontfix']" in message
    assert "Allowed labels" in message
    assert github.issues[7].labels == []


async def test_label_outside_the_allowlist_is_rejected(call, github):
    args = {"issue_number": 7, "labels": ["duplicate"]}
    result = await call("apply_labels", args, write=True, allowed_labels=("bug",))
    assert "not allowed" in error(result)
    assert github.issues[7].labels == []


async def test_too_many_labels_are_rejected(call, github):
    args = {"issue_number": 7, "labels": LABELS[:5]}
    assert "limit is 4" in error(await call("apply_labels", args, write=True))
    assert github.issues[7].labels == []


async def test_label_limit_counts_labels_already_on_the_issue(call, github):
    await call("apply_labels", {"issue_number": 7, "labels": LABELS[:3]}, write=True)

    result = await call("apply_labels", {"issue_number": 7, "labels": LABELS[3:5]}, write=True)

    assert "would have 5 labels" in error(result)
    assert github.issues[7].labels == LABELS[:3]


async def test_reapplying_an_existing_label_does_not_count_twice(call, github):
    github.issues[7].labels = LABELS[:4]
    result = data(await call("apply_labels", {"issue_number": 7, "labels": ["bug"]}, write=True))
    assert result["message"] == "labels applied"


async def test_pull_requests_cannot_be_written_to(call, github):
    github.issues[7].is_pull_request = True

    labels = await call("apply_labels", {"issue_number": 7, "labels": ["bug"]}, write=True)
    comment = await call("post_comment", {"issue_number": 7, "body": "hello"}, write=True)

    assert "pull request" in error(labels)
    assert "pull request" in error(comment)
    assert github.issues[7].labels == []
    assert github.comments == {}


async def test_empty_label_list_is_rejected_by_the_schema(call):
    result = await call("apply_labels", {"issue_number": 7, "labels": []}, write=True)
    assert "at least 1 item" in error(result)


async def test_comment_is_posted_when_writes_are_on(call, github):
    result = data(await call("post_comment", {"issue_number": 7, "body": "Thanks!"}, write=True))
    assert result["message"] == "comment posted"
    assert github.comments[7] == ["Thanks!"]


async def test_second_comment_on_the_same_issue_is_rejected(call, github):
    await call("post_comment", {"issue_number": 7, "body": "first"}, write=True)
    result = await call("post_comment", {"issue_number": 7, "body": "second"}, write=True)
    assert "already commented" in error(result)
    assert github.comments[7] == ["first"]


async def test_long_comment_is_rejected(call, github):
    result = await call("post_comment", {"issue_number": 7, "body": "x" * 2000}, write=True)
    assert "limit is 1500" in error(result)
    assert github.comments == {}


async def test_closed_issue_cannot_be_changed(call, github):
    result = await call("post_comment", {"issue_number": 9, "body": "hello"}, write=True)
    assert "closed" in error(result)
    assert github.comments == {}


async def test_writes_to_another_issue_are_rejected_when_bound(call, github):
    args = {"issue_number": 1, "labels": ["bug"]}
    result = await call("apply_labels", args, write=True, issue=7)
    assert "only allows writes to issue #7" in error(result)
    assert github.issues[1].labels == []


async def test_bound_server_can_still_read_other_issues(call):
    assert data(await call("get_issue", {"number": 1}, issue=7))["number"] == 1


async def test_failed_comment_can_be_retried(call, github):
    github.add_comment = fail_once(github.add_comment)
    args = {"issue_number": 7, "body": "hello"}

    assert "502" in error(await call("post_comment", args, write=True))
    assert github.comments == {}

    assert data(await call("post_comment", args, write=True))["message"] == "comment posted"
    assert github.comments[7] == ["hello"]
