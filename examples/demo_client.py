"""Drive the server the way a real MCP client does: start it as a subprocess and
talk to it over stdio.

    uv run python examples/demo_client.py owner/name 7

Reads the repo, then tries the write tools. Writes are forced into dry-run mode
here, so running this never changes anything on GitHub. A public repo needs no token.
"""

import asyncio
import os
import sys

from mcp import Client, StdioServerParameters


def show(title: str, result) -> None:
    print(f"\n--- {title}{' (error result)' if result.is_error else ''}")
    for block in result.content:
        print(block.text)


async def main(repo: str, issue: int) -> None:
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "issue_triage_mcp"],
        # TRIAGE_WRITE=0 wins over anything in .env, so the demo is always a dry run.
        env={**os.environ, "TRIAGE_REPO": repo, "TRIAGE_WRITE": "0"},
    )
    async with Client(server) as client:
        tools = (await client.list_tools()).tools
        print("tools:", ", ".join(tool.name for tool in tools))

        show("server_status", await client.call_tool("server_status"))
        show("list_labels", await client.call_tool("list_labels"))
        show(f"get_issue {issue}", await client.call_tool("get_issue", {"number": issue}))
        show("search_issues 'crash'", await client.call_tool("search_issues", {"query": "crash"}))

        labels = (await client.call_tool("list_labels")).structured_content["result"]
        show(
            f"apply_labels {labels[:1]}",
            await client.call_tool("apply_labels", {"issue_number": issue, "labels": labels[:1]}),
        )
        show(
            "apply_labels with a label that does not exist",
            await client.call_tool(
                "apply_labels", {"issue_number": issue, "labels": ["no-such-label"]}
            ),
        )
        show(
            "post_comment",
            await client.call_tool(
                "post_comment", {"issue_number": issue, "body": "Thanks for the report."}
            ),
        )
        show(
            "post_comment a second time",
            await client.call_tool("post_comment", {"issue_number": issue, "body": "Again."}),
        )
        show("get_issue 0", await client.call_tool("get_issue", {"number": 0}))


if __name__ == "__main__":
    if len(sys.argv) != 3 or not sys.argv[2].isdigit():
        sys.exit("usage: demo_client.py owner/name issue_number")
    asyncio.run(main(sys.argv[1], int(sys.argv[2])))
