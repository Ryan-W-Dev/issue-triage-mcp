"""Settings for one server process.

Everything here comes from the environment of whoever starts the server. None of
it is a tool argument, so a model connected to the server cannot change the repo,
turn on real writes or widen the label list.
"""

import os
import re
from dataclasses import dataclass


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    repo: str
    write: bool = False
    issue: int | None = None
    allowed_labels: tuple[str, ...] | None = None
    max_labels: int = 4
    max_comment_chars: int = 1500

    @classmethod
    def from_env(cls, env: dict | None = None) -> "Settings":
        env = os.environ if env is None else env

        repo = env.get("TRIAGE_REPO", "").strip()
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
            raise ConfigError(f"TRIAGE_REPO must look like owner/name, got {repo!r}")

        issue = None
        raw_issue = env.get("TRIAGE_ISSUE", "").strip()
        if raw_issue:
            if not raw_issue.isdigit() or int(raw_issue) < 1:
                raise ConfigError(f"TRIAGE_ISSUE must be a positive number, got {raw_issue!r}")
            issue = int(raw_issue)

        allowed = None
        raw_labels = env.get("TRIAGE_ALLOWED_LABELS", "").strip()
        if raw_labels:
            allowed = tuple(label.strip() for label in raw_labels.split(",") if label.strip())

        # Only the exact value "1" turns writes on, so a typo leaves the server in dry run.
        return cls(
            repo=repo,
            write=env.get("TRIAGE_WRITE", "").strip() == "1",
            issue=issue,
            allowed_labels=allowed,
        )
