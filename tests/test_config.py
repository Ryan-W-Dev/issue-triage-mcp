import pytest

from issue_triage_mcp.config import ConfigError, Settings


def test_defaults_are_the_safe_ones():
    settings = Settings.from_env({"TRIAGE_REPO": "octo/demo"})
    assert settings.write is False
    assert settings.issue is None
    assert settings.allowed_labels is None


def test_all_options_are_read():
    settings = Settings.from_env(
        {
            "TRIAGE_REPO": "octo/demo",
            "TRIAGE_WRITE": "1",
            "TRIAGE_ISSUE": "7",
            "TRIAGE_ALLOWED_LABELS": "bug, priority: high ,",
        }
    )
    assert settings.write is True
    assert settings.issue == 7
    assert settings.allowed_labels == ("bug", "priority: high")


@pytest.mark.parametrize("value", ["true", "yes", "0", "on", ""])
def test_only_the_value_1_turns_writes_on(value):
    settings = Settings.from_env({"TRIAGE_REPO": "octo/demo", "TRIAGE_WRITE": value})
    assert settings.write is False


@pytest.mark.parametrize("repo", ["", "demo", "octo/demo/extra", "octo/de mo"])
def test_bad_repo_is_rejected(repo):
    with pytest.raises(ConfigError, match="owner/name"):
        Settings.from_env({"TRIAGE_REPO": repo})


@pytest.mark.parametrize("issue", ["abc", "0", "-3", "1.5"])
def test_bad_issue_number_is_rejected(issue):
    with pytest.raises(ConfigError, match="TRIAGE_ISSUE"):
        Settings.from_env({"TRIAGE_REPO": "octo/demo", "TRIAGE_ISSUE": issue})
