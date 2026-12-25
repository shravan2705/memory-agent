# memory-agent — give an AI assistant long-term memory

[![ci](https://github.com/shravan2705/memory-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/shravan2705/memory-agent/actions/workflows/ci.yml)

Chatbots forget everything when the conversation ends. This repo adds **long-term memory**
that survives restarts, in about 250 lines of Python and one SQLite file. No vector database,
no framework.

It shows the four things every agent memory needs:

| | How it works here |
|---|---|
| **Save** | Pick out durable facts ("my name is…", "we run on…") and store them with an importance score |
| **Recall** | Rank memories by `0.6 × relevance + 0.25 × recency + 0.15 × importance` |
| **Update** | A new fact with the same key (`user.cloud`) replaces the old one, and the old one is kept as history |
| **Admit gaps** | If nothing relevant is stored, it says so instead of guessing |

<picture>
  <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/flow-dark-narrow.svg">
  <source media="(max-width: 600px)" srcset="docs/flow-light-narrow.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/flow-dark.svg">
  <img src="docs/flow-light.svg" width="100%" alt="A message is searched for durable facts, which are saved in SQLite. A changed fact replaces the old one, which is kept as history. On each question, memories are ranked and only relevant ones reach the agent.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/results-dark-narrow.svg">
  <source media="(max-width: 600px)" srcset="docs/results-light-narrow.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/results-dark.svg">
  <img src="docs/results-light.svg" width="100%" alt="Relevance counts for 60 percent of the score, recency 25 percent and importance 15 percent.">
</picture>

## Run it (Python 3.9+, nothing to install)

```bash
git clone https://github.com/shravan2705/memory-agent
cd memory-agent
python3 demo.py
python3 -m unittest discover -s tests    # 12 tests
```

The demo runs three conversations days apart, reopening the database each time as a fresh
process would. Real output (trimmed):

```text
========== Day 0: new session (0 memories on disk) ==========
User: Hi, my name is Alex and I'm a platform engineer at a fintech startup.
   saved     [user.name] The user's name is Alex.
   saved     [user.role] The user is a platform engineer.
User: We run on AWS with EKS.
   saved     [user.cloud] The team runs on AWS.

========== Day 3: new session (5 memories on disk) ==========
User: Can I restart the payments service now?
   recalled  0.61  (rel 0.47, recency 0.86)  the payments service must never restart during business hours
Assistant (offline): From what you've told me: the payments service must never restart during business hours

User: What is our on-call rota?
Assistant (offline): I don't have anything about that in memory yet.

========== Day 45: new session (5 memories on disk) ==========
User: We migrated to GCP last month.
   saved     [user.cloud] The team runs on GCP (changed recently).
User: Which cloud do we run on?
   recalled  0.69  (rel 0.53, recency 1.00)  The team runs on GCP (changed recently).

History of user.cloud (old values are kept, not deleted):
  - The team runs on AWS.
  - The team runs on GCP (changed recently).
```

Notice the recency column: the Terraform preference from day 0 scores only 0.11 for recency
by day 45 (half-life 14 days). It's still recalled because it's the only relevant memory, but
newer facts would beat it.

## Offline vs live

- **Offline (default):** simple rules in `memagent/extract.py` decide what to save. They're
  predictable, so they're good for learning and testing, but they only catch the patterns they know.
- **Live (`--live`):** Claude sees the recalled memories in its system prompt and decides for
  itself what to save, by calling a `save_memory` tool.

```bash
pip install -r requirements.txt
ant auth login            # or: export ANTHROPIC_API_KEY=...  (ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)
python3 demo.py --live
```

## Security view

How this project maps to the [OWASP Top 10 for Agentic Applications](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/), including what it does **not** cover.

| Risk | Control in this repo | Proof | Not covered |
|---|---|---|---|
| **ASI06 Memory and Context Poisoning** | A changed fact replaces the old one but the history is kept, and unrelated memories never reach the model | `test_same_key_supersedes_but_keeps_history`, `test_min_relevance_filters_noise` | Planted facts: nothing checks whether a saved memory is true |

## Files

```
memagent/store.py     SQLite memory: remember, recall (scored), supersede, history, forget
memagent/extract.py   offline rules for what is worth remembering
memagent/agent.py     the assistant: recall -> save -> reply (offline or with Claude)
demo.py               three sessions, days apart, with a pretend clock
tests/                12 tests: restart survival, superseding, recency decay, extraction, live tool flow
```

## Limits, and what to change for production

- **Relevance is word overlap,** so "infrastructure as code" won't match "Terraform". Swap in
  embeddings in `recall()`. Nothing else has to change.
- **Memory is personal data.** Keep one store per user, let users see and delete what's stored
  (`forget()`), and don't save secrets or passwords. The live tool description tells the model not to
  save one-off details.
- **Memories can be wrong or planted.** Treat them as hints, not instructions. Never let a
  memory grant permissions.

Related: [build-ai-agents](https://github.com/shravan2705/build-ai-agents) ·
[rag-from-scratch](https://github.com/shravan2705/rag-from-scratch) ·
[mcp-server-starter](https://github.com/shravan2705/mcp-server-starter)

MIT licensed.
