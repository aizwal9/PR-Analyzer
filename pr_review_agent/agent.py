"""
PR Review Agent — Root Agent Definition.

Wires together the full multiagent pipeline using Google ADK:

    SequentialAgent (root_agent)
    ├── ingestion_agent      [LlmAgent]  — Fetches PR diff from GitHub → session.state
    ├── parallel_analysis    [ParallelAgent]
    │   ├── security_agent   [LlmAgent]  — OWASP / secrets / injection scan
    │   ├── quality_agent    [LlmAgent]  — Complexity / naming / docs review
    │   └── coverage_agent   [LlmAgent]  — Test coverage estimation
    └── writer_agent         [LlmAgent]  — Synthesizes findings → posts PR comment

ADK discovers this module via the `root_agent` export when running:
    adk run pr_review_agent
    adk web  (then select pr_review_agent)
"""

import os
from dotenv import load_dotenv

# Load .env BEFORE any ADK/Vertex AI imports so env vars are set in time
load_dotenv()

from google.adk.agents import SequentialAgent, ParallelAgent  # noqa: E402

from pr_review_agent.sub_agents.ingestion import ingestion_agent  # noqa: E402
from pr_review_agent.sub_agents.security import security_agent    # noqa: E402
from pr_review_agent.sub_agents.quality import quality_agent      # noqa: E402
from pr_review_agent.sub_agents.coverage import coverage_agent    # noqa: E402
from pr_review_agent.sub_agents.writer import writer_agent        # noqa: E402

# ── Phase 2: Parallel fan-out ─────────────────────────────────────────────────
# All three analysis agents run SIMULTANEOUSLY on the same PR diff in session state.
# This reduces total analysis time to the duration of the slowest single agent.
parallel_analysis = ParallelAgent(
    name="parallel_analysis_phase",
    description=(
        "Runs security scanning, code quality review, and test coverage analysis "
        "concurrently on the fetched PR diff."
    ),
    sub_agents=[
        security_agent,   # → session.state["security_findings"]
        quality_agent,    # → session.state["quality_findings"]
        coverage_agent,   # → session.state["coverage_findings"]
    ],
)

# ── Root Pipeline: Sequential orchestration ───────────────────────────────────
# ADK requires the root agent to be named exactly `root_agent`.
root_agent = SequentialAgent(
    name="pr_review_pipeline",
    description=(
        "Autonomous PR Review Agent: given a GitHub repo and PR number, "
        "fetches the diff, runs parallel security/quality/coverage analysis, "
        "then synthesizes and posts a structured Markdown review comment."
    ),
    sub_agents=[
        ingestion_agent,    # Step 1 — Fetch PR diff & metadata → session.state
        parallel_analysis,  # Step 2 — Security + Quality + Coverage in parallel
        writer_agent,       # Step 3 — Synthesize all findings → post to GitHub
    ],
)
