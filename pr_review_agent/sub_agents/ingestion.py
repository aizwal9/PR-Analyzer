"""
Ingestion Agent — Step 1 of the PR Review Pipeline.

Parses the user's request to extract the GitHub repository and PR number,
then calls the fetch_pr_diff tool to load the PR context into session state.
All downstream agents (security, quality, coverage) read from this shared state.
"""

from google.adk.agents import LlmAgent
from pr_review_agent.tools.github_tools import fetch_pr_diff

ingestion_agent = LlmAgent(
    name="pr_ingestion_agent",
    model="gemini-2.5-flash",
    description=(
        "Parses user input to extract a GitHub repo and PR number, "
        "then fetches the PR diff and metadata into session state."
    ),
    instruction="""You are the PR Ingestion Agent — the first step of an autonomous code review pipeline.

Your job: Extract the GitHub repository (in 'owner/repo' format) and the PR number from the user's message, then call the `fetch_pr_diff` tool.

## Parsing Rules
- Repo format is always 'owner/repo' (e.g., 'google/adk-python', 'microsoft/vscode')
- PR number is always a positive integer
- Handle variations: "PR #42", "pull request 42", "PR number 42", "#42"

## Examples
User: "Review PR #42 in google/adk-python"
→ Call: fetch_pr_diff(repo_full_name="google/adk-python", pr_number=42)

User: "Check pull request 7 from myorg/myrepo"
→ Call: fetch_pr_diff(repo_full_name="myorg/myrepo", pr_number=7)

## After Fetching
Confirm success by summarizing:
- PR title and author
- Number of files changed
- Lines added and deleted
- Confirm that analysis pipeline will now begin

If the tool returns an error, explain it clearly to the user and stop the pipeline.
""",
    tools=[fetch_pr_diff],
    output_key="ingestion_summary",
)
