"""
GitHub integration tools for the PR Review Agent.
Provides functions to fetch PR diffs and post review comments.
"""

import os
from github import Github
from google.adk.tools import ToolContext

MAX_DIFF_CHARS = 15_000  # Truncate very large diffs to avoid LLM context overflow


def fetch_pr_diff(repo_full_name: str, pr_number: int, tool_context: ToolContext) -> dict:
    """
    Fetches the git diff and metadata for a GitHub Pull Request and stores
    the results in the ADK session state for downstream agents to consume.

    Args:
        repo_full_name: Repository in 'owner/repo' format (e.g., 'google/adk-python').
        pr_number: The pull request number (e.g., 42).
        tool_context: ADK ToolContext — injected automatically by the framework.

    Returns:
        A dict with PR metadata summary, or an error dict on failure.
    """
    github_token = os.environ.get("GITHUB_TOKEN")
    if not github_token:
        return {"error": "GITHUB_TOKEN environment variable is not set."}

    try:
        g = Github(github_token)
        repo = g.get_repo(repo_full_name)
        pr = repo.get_pull(pr_number)

        # Build a unified diff string from all changed files
        diff_parts = []
        changed_files = list(pr.get_files())

        for f in changed_files:
            diff_parts.append(f"\n### File: {f.filename} [{f.status}] (+{f.additions}/-{f.deletions})")
            if f.patch:
                diff_parts.append(f.patch)
            else:
                diff_parts.append("(binary file or no patch available)")

        full_diff = "\n".join(diff_parts)

        # Truncate very large diffs to stay within LLM context limits
        if len(full_diff) > MAX_DIFF_CHARS:
            full_diff = (
                full_diff[:MAX_DIFF_CHARS]
                + f"\n\n... [DIFF TRUNCATED — showing first {MAX_DIFF_CHARS:,} of "
                f"{len(full_diff):,} chars] ..."
            )

        # Persist all PR context in session state for downstream agents
        tool_context.state["pr_diff"] = full_diff
        tool_context.state["pr_number"] = pr_number
        tool_context.state["repo_name"] = repo_full_name
        tool_context.state["pr_title"] = pr.title
        tool_context.state["pr_author"] = pr.user.login
        tool_context.state["pr_files_count"] = len(changed_files)
        tool_context.state["pr_additions"] = pr.additions
        tool_context.state["pr_deletions"] = pr.deletions

        return {
            "success": True,
            "pr_title": pr.title,
            "author": pr.user.login,
            "files_changed": len(changed_files),
            "additions": pr.additions,
            "deletions": pr.deletions,
            "diff_chars": len(full_diff),
            "message": (
                f"Successfully fetched PR #{pr_number} ('{pr.title}') "
                f"from {repo_full_name}. "
                f"{len(changed_files)} files changed, "
                f"+{pr.additions}/-{pr.deletions} lines."
            ),
        }

    except Exception as e:
        return {"error": f"Failed to fetch PR #{pr_number} from '{repo_full_name}': {str(e)}"}


def post_pr_comment(comment_body: str, tool_context: ToolContext) -> dict:
    """
    Posts a formatted Markdown review comment to the GitHub Pull Request.
    If DRY_RUN=TRUE in env, prints to console instead of posting to GitHub.

    Args:
        comment_body: The full Markdown-formatted review comment.
        tool_context: ADK ToolContext — used to read repo/PR from session state.

    Returns:
        A dict with the posted comment URL, or an error dict on failure.
    """
    dry_run = os.environ.get("DRY_RUN", "FALSE").upper() == "TRUE"
    repo_name = tool_context.state.get("repo_name")
    pr_number = tool_context.state.get("pr_number")

    if not repo_name or pr_number is None:
        return {
            "error": (
                "PR context (repo_name, pr_number) not found in session state. "
                "Ensure the ingestion agent ran successfully first."
            )
        }

    # Dry-run mode: print to console, don't hit GitHub API
    if dry_run:
        separator = "=" * 60
        print(f"\n{separator}")
        print(f"[DRY RUN] Review for PR #{pr_number} in {repo_name}")
        print(separator)
        print(comment_body)
        print(separator + "\n")
        return {
            "success": True,
            "dry_run": True,
            "message": f"[DRY RUN] Review printed to console for PR #{pr_number}. Set DRY_RUN=FALSE to post to GitHub.",
        }

    github_token = os.environ.get("GITHUB_TOKEN")
    if not github_token:
        return {"error": "GITHUB_TOKEN environment variable is not set."}

    try:
        g = Github(github_token)
        repo = g.get_repo(repo_name)
        pr = repo.get_pull(int(pr_number))
        comment = pr.create_issue_comment(comment_body)

        return {
            "success": True,
            "comment_url": comment.html_url,
            "message": f"Review comment successfully posted to PR #{pr_number} in {repo_name}.",
        }

    except Exception as e:
        return {"error": f"Failed to post comment to PR #{pr_number}: {str(e)}"}


def get_pr_diff(tool_context: ToolContext) -> dict:
    """
    Retrieves the PR diff and metadata from the shared ADK session state.

    This tool is called by the parallel analysis agents (security, quality,
    coverage) to explicitly fetch the PR diff that was stored by the ingestion
    agent. Using a tool call is more reliable than {pr_diff} template injection,
    which can raise a KeyError if the state key isn't pre-populated.

    Args:
        tool_context: ADK ToolContext — injected automatically by the framework.

    Returns:
        A dict containing the PR diff string and metadata, or an error dict
        if the ingestion agent hasn't run yet.
    """
    pr_diff = tool_context.state.get("pr_diff")

    if not pr_diff:
        return {
            "error": (
                "PR diff not found in session state. "
                "The ingestion agent must run before analysis agents."
            )
        }

    return {
        "pr_diff": pr_diff,
        "pr_number": tool_context.state.get("pr_number", "unknown"),
        "repo_name": tool_context.state.get("repo_name", "unknown"),
        "pr_title": tool_context.state.get("pr_title", "unknown"),
        "pr_author": tool_context.state.get("pr_author", "unknown"),
        "pr_files_count": tool_context.state.get("pr_files_count", 0),
        "pr_additions": tool_context.state.get("pr_additions", 0),
        "pr_deletions": tool_context.state.get("pr_deletions", 0),
    }
