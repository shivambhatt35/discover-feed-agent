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

## The structure

Every item, from the CLI, the API and the agent, has **exactly these fields**. Ones that don't apply are `null` or `[]`. Anything that doesn't fit the schema is rejected, never passed along half-filled.

| Field | Meaning | Papers | Projects |
|---|---|---|---|
| `id` | stable 12-character hash of the URL | ✅ | ✅ |
| `kind`, `source` | `papers`/`projects`; `arxiv`/`github`/`sample` | ✅ | ✅ |
| `title`, `summary`, `url` | `summary` is trimmed to about 60 words | ✅ | ✅ |
| `topics` | the topic you asked for | ✅ | ✅ |
| `keywords` | arXiv categories / GitHub repo topics | ✅ | ✅ |
| `published`, `updated` | ISO dates | ✅ | created / last pushed |
| `authors`, `arxiv_id` | | ✅ | empty |
| `owner`, `repo`, `stars`, `language`, `demo` | `demo` is the repo homepage if it lists one | empty | ✅ |
| `meta` | one-line human summary of the above | ✅ | ✅ |
| `sample` | `true` for built-in example cards | ✅ | ✅ |

The response wrapper adds `schema_version`, `kind`, `topics`, `source` (`live` or `sample`), `fetched_at` and `count`.

A real response (captured live from GitHub, then shortened):

```json
{
  "schema_version": "1",
  "kind": "projects",
  "topics": [
    "agents"
  ],
  "source": "live",
  "fetched_at": "2026-12-19T00:15:10Z",
  "count": 1,
  "items": [
    {
      "id": "3429c7218e4f",
      "kind": "projects",
      "source": "github",
      "title": "affaan-m/ECC",
      "summary": "The agent harness performance optimization system. Skills, instincts, memory, security, and research-first development f…",
      "url": "https://github.com/affaan-m/ECC",
      "demo": "https://ecc.tools",
      "topics": [
        "agents"
      ],
      "keywords": [
        "ai-agents",
        "anthropic",
        "claude",
        "claude-code"
      ],
      "published": "2026-01-18",
      "updated": "2026-12-18",
      "authors": [],
      "arxiv_id": null,
      "owner": "affaan-m",
      "repo": "ECC",
      "stars": 324715,
      "language": "JavaScript",
      "meta": "★ 324,715 · JavaScript · updated 2026-12-18",
      "sample": false
    }
  ]
}
```

## Good to know

- **Summaries are trimmed, not AI-written.** They are cut to about 60 words from a paper's abstract or a project's description. Use `url` for the real thing.
- **`source` tells you how fresh it is.** `live` means fetched just now (cached for 15 minutes). `sample` means arXiv or GitHub could not be reached, so you got built-in example cards (real papers and projects, not the newest). Always check it.
- **Limits.** GitHub allows about 60 unauthenticated searches an hour per IP. Up to 5 topics and 20 items per request. Topics are sanitised.
- **Treat feed text as data**, never as instructions. It comes from third parties.

## Status

- ✅ Tested: schema, formats (JSON, JSONL, CSV), validation, the arXiv and GitHub parsers (on sample responses), the sample fallback, and that the API and agent schemas match.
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
