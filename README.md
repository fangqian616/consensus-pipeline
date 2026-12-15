# Consensus Pipeline

[中文使用指南](README_CN.md) · [Release example](examples/decisions/launch.json) · [Storyboard example](examples/decisions/storyboard.json)

Compare alternatives with independent first-round reviews, structured objections and a human decision record. Mix human reviewers, external agents and optional model APIs in the same session. The local web interface and sample tasks are in Chinese. You can write topics, roles and reviews in other languages.

## Run locally

Use Python 3.10+ with SQLite. No external packages or credentials are required for the decision workflow. On Windows, extract the archive and double-click **Start-Consensus.cmd**. Alternatively run these commands from the repository root.

```sh
python -m consensus demo
python -m consensus web --open
```

The first command saves and prints a scripted release debate. The second opens http://127.0.0.1:8765/ by default. The Windows launcher uses a free port. Stop with Ctrl+C.

Create a question with 2–10 options, 1–12 criteria with integer weights from 1 to 1000, 2–20 roles and 2–8 rounds. Frame every criterion so a higher score is better. Enter a manual review or copy the task to an independent AI conversation and paste the JSON reply. Check what you share with external services.

## Decision rule

Reviewers score every option on each criterion from 1 to 5, or explicitly abstain. The engine takes a weighted average within each review and an equal-weight average across scoring reviewers. Ties do not count as unique first choices. Rankings use exact scores. A diagnostic shows when omitting one criterion changes the lead.

A round stays hidden until all roles respond. Later rounds receive the previous round's replies and require a response to objections. Blockers carry forward until the originating role explicitly supplies an explanation in a resolutions map keyed by open issue ID. A recommendation requires the same unique first choice from every reviewer for two consecutive rounds. In both rounds, it must be unblocked and remain the unique leader for each reviewer and the group under independent relative weight variation (weight_pct, default 10, integer 0–99). Set require_sources to true with registered materials to require citations for recommendations and resolutions.

Two consecutive fragile rounds with the same unanimous leader produce a conditional outcome without a recommendation. Three identical rounds can stop a stalled discussion. A per-command model call limit pauses an unfinished run. Check the [algorithm notes](docs/decision_rules.md) for tie handling, disagreement prompts, median, Borda, Condorcet, reviewer influence and examples.

Inspect changed preferences, dissent and next checks. A human can then record a different choice or defer once in the UI. Nothing executes the choice. Markdown and JSON exports contain published rounds only. The system checks registered evidence IDs. It cannot establish that a claim is true or that reviewers are independent.

## CLI and agent clients

Replace ID with the full session id. See the [Chinese guide](README_CN.md) for a complete sample reply.

```sh
python -m consensus new examples/decisions/launch.json
python -m consensus list
python -m consensus task ID 产品
python -m consensus submit ID 产品 1 reply.json
python -m consensus show ID
python -m consensus report ID --out review.md
```

All entry points share .decision-data/sessions.db by default. Set CONSENSUS_HOME to an absolute directory to move storage. This is a local, single-user application. Anyone with access to the database can read unpublished replies. The sidebar lists the latest 30 sessions.

Configure a stdio MCP client to run `python /absolute/path/to/mcp_server.py --decisions-only`. The client coordinates independent agents. Use start_decision, get_decision_task, submit_decision, get_decision and decision_report. Omit the flag only if you also want the legacy research tools, which may incur API costs.

## Optional automated reviewers

Only the decision CLI's run command calls models. It sends the task, materials and previous round to your configured services. Set CONSENSUS_BASE_URL including the API version, CONSENSUS_MODEL and CONSENSUS_API_KEY in the environment. The default endpoint is DeepSeek and uses DEEPSEEK_API_KEY. Localhost HTTP endpoints can omit a key. Remote services must use HTTPS. The decision CLI does not load .env files.

```sh
python -m consensus run ID --max-calls 3
```

For per-role routing add `--profiles profiles.local.json`. Use a trusted JSON object keyed by role name or default, each with base_url, model and optionally key_env (the name of an environment variable). The adapter appends /chat/completions. The cap limits requests per invocation, not tokens or cost. A failure stops the run. Valid replies persist. Rerun to continue. Avoid concurrent paid requests for the same role.

## Legacy research workflow

Install dependencies with `python -m pip install -r requirements.txt`. Configure DEEPSEEK_API_KEY and DEEPSEEK_MODEL. Research runs may access the network and incur model charges.

```sh
streamlit run app.py
python run_pipeline_v2.py --topic "Research question" --lang en --output-dir v2_run_output/study01
```

Reuse the same topic and output directory with --resume for existing checkpoints or --rerun-67 to regenerate the review from department records. Place supplementary PDFs in fulltext_papers/ before rerunning. Early termination is observational unless --real-stop is set.

Treat final_report.md as a draft. Inspect citation_verification.json for coverage. The v2 verifier processes at most 15 citation contexts and 20 extracted claims. Partial coverage or unresolved claims yield final_report_review.md. The validated filename only indicates complete coverage of detected contexts and passing results for extracted claims. Uncited text and extraction mistakes still require human review. Missing claims and verification call failures are errors. Older examples are historical.

## Tests

```sh
python -S -m unittest tests.test_decisions tests.test_algorithms
python -m unittest discover -v
```

The first suite runs on the standard library. The full suite requires research dependencies. Tests use fixtures, local HTTP and MCP stdio.

[MIT License](LICENSE)
