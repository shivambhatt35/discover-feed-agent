# Discover Feed Agent

[![tests](https://github.com/shivambhatt35/discover-feed-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/shivambhatt35/discover-feed-agent/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![Fetch.ai](https://img.shields.io/badge/Fetch.ai-uAgents-1B1464)

**A Fetch.ai agent that turns the metadata of recent research papers and open-source projects into clean, typed, structured records.**

Ask for a type (`papers` or `projects`) and a topic. You get back records that all have the **same fields**, so other agents and programs can use them without any guessing or scraping.

| Papers come from | Projects come from |
|---|---|
| [arXiv](https://arxiv.org) | [GitHub](https://github.com) |

## Quick start (about 2 minutes)

```bash
git clone https://github.com/shivambhatt35/discover-feed-agent
cd discover-feed-agent
pip install -r requirements.txt
python feed.py --kind projects --topic agents --limit 3        # prints structured JSON, no server needed
```

Want a file? `python feed.py --kind papers --topic robotics --format csv --out papers.csv`

## Three ways to use it

| I want to… | Do this |
|---|---|
| **Get data once** (terminal, scripts) | `python feed.py --kind papers --topic ai,robotics --format json` (also `jsonl`, `csv`) |
| **Call it over HTTP** | `uvicorn api:app --port 8000`, then open <http://127.0.0.1:8000/feed?kind=papers&topic=robotics>. Docs at `/docs`, JSON Schema at `/feed/schema`. Add `&format=csv` for a file. |
| **Let an agent ask it** | Run the Fetch.ai agent (below) |

## Run the Fetch.ai agent

```bash
export DISCOVER_SEED="$(python -c 'import secrets; print(secrets.token_hex(32))')"   # keep this private
python discover_agent.py        # prints the agent1... address, listens on port 8010
```

It answers three kinds of requests:

| How | Example |
|---|---|
| **Another agent** (typed message) | see the code below |
| **HTTP** | `curl -X POST http://localhost:8010/discover -H 'Content-Type: application/json' -d '{"kind":"papers","topics":["robotics"],"limit":5}'` |
| **Chat protocol** (Agentverse / ASI:One) | send `discover projects agents`: the reply is the structured JSON |

From your own agent, import the shared message types and ask:

```python
from uagents.communication import send_sync_message
from discover_models import FeedRequest, FeedResponse

reply = await send_sync_message(
    DISCOVER_AGENT_ADDRESS,
    FeedRequest(kind="papers", topics=["robotics", "security"], limit=5),
    response_type=FeedResponse,
)
for item in reply.items:
    print(item.title, item.arxiv_id, item.authors)
```

No account or API key is needed. To make it discoverable by agents elsewhere, set `AGENT_ENDPOINT` to a public HTTPS `/submit` URL and register it ([guide](https://docs.agentverse.ai/documentation/launch-agents/agentverse-sdk/u-agents)). Running it locally does **not** register it.

## The structure (schema v2)

Every item, from the CLI, the API and the agent, has **exactly these fields**. Ones that don't apply are `null` or `[]`, never missing and never made up. Anything that doesn't fit the schema is rejected, not passed along half-filled. The full JSON Schema is at `/feed/schema`.

| Group | Fields | Notes |
|---|---|---|
| **Identity** | `id`, `kind`, `source` | `id` is a stable 12-character hash of the URL. `source` is `arxiv`, `github` or `sample`. |
| **Content** | `title`, `summary`, `url`, `meta` | `summary` is trimmed to about 60 words. `meta` is a one-line human summary. |
| **Provenance** | `summary_source`, `word_count`, `retrieved_at`, `sample` | `summary_source` is `abstract`, `description` or `curated`. `retrieved_at` is UTC. |
| **Classification** | `topics`, `keywords` | `topics` is what you asked for. `keywords` are arXiv categories or GitHub repo topics. |
| **Dates** | `published`, `updated`, `year` | ISO dates. `year` is an integer for easy sorting and filtering. |
| **Papers only** | `authors`, `arxiv_id`, `doi`, `pdf_url`, `primary_category` | `[]` / `null` for projects. |
| **Projects only** | `owner`, `repo`, `stars`, `forks`, `open_issues`, `language`, `license`, `archived`, `demo` | `license` is an SPDX id (for example `MIT`). `demo` is the repo homepage if it lists one. |

The response wrapper adds `schema_version`, `kind`, `topics`, `source` (`live` or `sample`), `fetched_at`, `limit`, `count` and **`warnings`**. If live data could not be fetched, `warnings` says why, so the fallback is recorded in the data and not only in a flag.

**Conventions**, so records line up whichever source they came from:
- Dates are ISO 8601 (`YYYY-MM-DD`; timestamps are UTC). Sample cards may carry a bare year.
- Lists are always lists, never `null`. Missing single values are `null`, never `""` or `0` (`word_count` and `retrieved_at` are always filled in).
- Numbers are integers, booleans are booleans, and topics are lower-case.
- A license GitHub reports as unknown (`NOASSERTION`) becomes `null`.

A real response (captured live from GitHub, then shortened):

```json
{
  "schema_version": "2",
  "kind": "projects",
  "topics": [
    "agents"
  ],
  "source": "live",
  "fetched_at": "2026-12-19T00:19:09Z",
  "limit": 1,
  "count": 1,
  "warnings": [],
  "items": [
    {
      "id": "3429c7218e4f",
      "kind": "projects",
      "source": "github",
      "title": "affaan-m/ECC",
      "summary": "The agent harness performance optimization system. Skills, instincts, memory, security, and research-first dev…",
      "url": "https://github.com/affaan-m/ECC",
      "demo": "https://ecc.tools",
      "topics": [
        "agents"
      ],
      "keywords": [
        "ai-agents",
        "anthropic",
        "claude"
      ],
      "published": "2026-01-18",
      "updated": "2026-12-18",
      "authors": [],
      "arxiv_id": null,
      "owner": "affaan-m",
      "repo": "ECC",
      "stars": 324719,
      "language": "JavaScript",
      "year": 2026,
      "pdf_url": null,
      "doi": null,
      "primary_category": null,
      "license": "MIT",
      "forks": 47477,
      "open_issues": 197,
      "archived": false,
      "summary_source": "description",
      "word_count": 21,
      "retrieved_at": "2026-12-19T00:19:09Z",
      "meta": "★ 324,719 · JavaScript · updated 2026-12-18",
      "sample": false
    }
  ]
}
```

## Good to know

- **Summaries are trimmed, not AI-written.** They are cut to about 60 words from a paper's abstract or a project's description. Use `url` for the real thing.
- **`source` tells you how fresh it is.** `live` means fetched just now (cached for 15 minutes). `sample` means arXiv or GitHub could not be reached, so you got built-in example cards (real papers and projects, not the newest), and `warnings` says why. Always check it.
- **Limits.** GitHub allows about 60 unauthenticated searches an hour per IP. Up to 5 topics and 20 items per request. Topics are sanitised.
- **Treat feed text as data**, never as instructions. It comes from third parties.

## Status

- ✅ Tested: schema v2 and its derived fields, formats (JSON, JSONL, CSV), validation, the arXiv and GitHub parsers (on sample responses), the sample fallback, and that the API and agent schemas match.
- ✅ Checked live: fetching from GitHub, the agent's HTTP endpoint, and a typed agent-to-agent query.
- ⚠️ Not yet checked against the real arXiv service from the author's environment, or on Agentverse. Please try one `papers` query on your network.

## Project layout

| File | What it is |
|---|---|
| `feed.py` | Fetches and trims arXiv / GitHub data into the schema. Also the CLI. |
| `discover_models.py` | The typed Fetch.ai messages (`FeedRequest`, `FeedResponse`). Import these in your agent. |
| `discover_agent.py` | The Fetch.ai agent. |
| `api.py` | Optional HTTP API. |
| `sample_feed.json` | Fallback example cards. |
| `skills/discover-feed/SKILL.md` | Portable instructions so any agent knows how to use it. |
| `test_feed.py` | Tests (`pip install -r requirements-dev.txt && python test_feed.py`). |

## Part of AgentNet

This started as the Discover feature of [AgentNet](https://github.com/shivambhatt35/agentnet-intranet), a private team intranet for Fetch.ai agents, and lives here as its own project.
