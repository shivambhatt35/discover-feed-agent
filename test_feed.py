"""Run: python test_feed.py   (needs httpx; the agent-schema check also needs uagents and is skipped without it)"""
import csv, io, json, os
from fastapi.testclient import TestClient
import feed as F
from api import app

F.fetch_live = lambda *a, **k: (_ for _ in ()).throw(OSError("offline"))   # force the sample fallback, no network in tests
c = TestClient(app)
need = set(F.FeedItem.model_fields)

# --- sample fallback + schema
r = c.get("/feed?kind=papers&topic=ai&limit=2").json()
assert r["schema_version"] == "2" and r["source"] == "sample" and r["count"] == len(r["items"]) == 2 and r["limit"] == 2 and r["fetched_at"].endswith("Z")
assert len(r["warnings"]) == 1 and "built-in sample cards" in r["warnings"][0] and "OSError" in r["warnings"][0], "a fallback is recorded in the data"
assert all(i["word_count"] == len(i["summary"].split()) <= 60 and i["summary_source"] == "curated" and i["retrieved_at"] == r["fetched_at"] for i in r["items"])
assert all(i["year"] == int(i["published"][:4]) for i in r["items"]), "year is derived from published"
assert all(set(i) == need for i in r["items"]), "every item has exactly the schema's fields"
p = r["items"][0]; assert p["arxiv_id"] and p["authors"] and p["sample"] and p["source"] == "sample" and len(p["id"]) == 12
pr = c.get("/feed?kind=projects&topic=agents&limit=1").json()["items"][0]
assert pr["owner"] and pr["repo"] and pr["title"] == pr["owner"] + "/" + pr["repo"]
assert pr["id"] == c.get("/feed?kind=projects&topic=agents&limit=1").json()["items"][0]["id"], "ids are stable"
assert all(set(i) == need and i["sample"] and i["id"] for i in F.load_sample()), "sample cards use the full schema"
r = c.get("/feed?kind=projects&topic=robotics").json(); assert all("robotics" in i["topics"] for i in r["items"])
assert "FeedItem" in c.get("/feed/schema").json()["$defs"]

# --- formats and validation
rows = list(csv.reader(io.StringIO(c.get("/feed?kind=projects&topic=ai&limit=3&format=csv").text)))
assert rows[0] == F.COLUMNS and len(rows) == 4
lines = c.get("/feed?kind=papers&topic=ai&limit=3&format=jsonl").text.strip().split("\n"); assert len(lines) == 3 and set(json.loads(lines[0])) == need
assert c.get("/feed?kind=nope").status_code == 422 and c.get("/feed?format=xml").status_code == 422
assert c.get("/feed?kind=papers&topic=<script>x</script>").json()["topics"] == ["scriptxscript"], "topics are sanitised"
assert len(c.get("/feed?limit=999").json()["items"]) <= 20, "limit is capped"
assert F.clean_topics("AI, ai , robotics,,") == ["ai", "robotics"] and F.clean_topics("") == ["ai"]
assert len(F.summarise("word " * 200).split()) == 60 and F.summarise("Short one.") == "Short one."

# --- a successful live fetch: no warnings, source=live, source-specific summary_source
F._cache.clear()
F.fetch_live = lambda kind, topic, limit: [dict(F.parse_github({"items": [{"full_name": "o/r%d" % n, "description": "d", "html_url": "https://github.com/o/r%d" % n, "stargazers_count": n, "pushed_at": "2026-01-01"}]})[0], topics=[topic]) for n in range(limit)]
live = F.get_feed("projects", ["ai"], 3)
assert live["source"] == "live" and live["warnings"] == [] and live["count"] == 3 and live["limit"] == 3 and all(i["summary_source"] == "description" and not i["sample"] for i in live["items"])
F.fetch_live = lambda *a, **k: (_ for _ in ()).throw(OSError("offline")); F._cache.clear()

# --- parsers (canned live responses)
atom = b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2601.00001v2</id><updated>2026-01-05T00:00:00Z</updated><published>2026-01-02T00:00:00Z</published><title>A  Test
 Paper</title><summary>First sentence. Second sentence.</summary><author><name>Ada L</name></author><author><name>B C</name></author><link rel="alternate" href="http://arxiv.org/abs/2601.00001v2"/><link title="pdf" href="http://arxiv.org/pdf/2601.00001v2" rel="related" type="application/pdf"/><arxiv:doi xmlns:arxiv="http://arxiv.org/schemas/atom">10.1234/abc</arxiv:doi><arxiv:primary_category xmlns:arxiv="http://arxiv.org/schemas/atom" term="cs.RO"/><category term="cs.RO"/><category term="cs.AI"/></entry></feed>'''
q = F.normalise(F.parse_arxiv(atom)[0], "papers", "arxiv", ["robotics"])
assert (q["title"], q["arxiv_id"], q["authors"], q["keywords"], q["published"], q["updated"], q["topics"], q["meta"]) == \
    ("A Test Paper", "2601.00001", ["Ada L", "B C"], ["cs.RO", "cs.AI"], "2026-01-02", "2026-01-05", ["robotics"], "Ada L et al. · 2026-01-02")
assert (q["pdf_url"], q["doi"], q["primary_category"], q["year"], q["summary_source"], q["word_count"]) == ("http://arxiv.org/pdf/2601.00001v2", "10.1234/abc", "cs.RO", 2026, "abstract", 4)
g = F.parse_github({"items": [
    {"full_name": "acme/bot", "description": "A robot.", "html_url": "https://github.com/acme/bot", "homepage": "https://demo.example", "stargazers_count": 1234, "language": "Rust", "pushed_at": "2026-03-04T01:02:03Z", "created_at": "2020-05-06T00:00:00Z", "topics": ["robotics", "ros"], "license": {"spdx_id": "MIT"}, "forks_count": 56, "open_issues_count": 7, "archived": False},
    {"full_name": "o/s", "description": None, "html_url": "u", "homepage": "javascript:x", "stargazers_count": 1, "language": None, "pushed_at": "2026-02-03"}]})
a = F.normalise(g[0], "projects", "github", ["robotics"]); b = F.normalise(g[1], "projects", "github", ["robotics"])
assert (a["owner"], a["repo"], a["stars"], a["language"], a["keywords"], a["published"], a["updated"], a["demo"]) == ("acme", "bot", 1234, "Rust", ["robotics", "ros"], "2020-05-06", "2026-03-04", "https://demo.example")
assert (a["license"], a["forks"], a["open_issues"], a["archived"], a["year"], a["summary_source"]) == ("MIT", 56, 7, False, 2020, "description")
assert b["license"] is None and b["forks"] is None, "missing metadata stays null, never invented"
assert F.parse_github({"items": [{"full_name": "a/b", "html_url": "u", "license": {"spdx_id": "NOASSERTION"}}]})[0]["license"] is None
assert "★ 1,234" in a["meta"] and b["demo"] is None and b["summary"] == "No description provided."
try: F.FeedItem(id="x"); raise SystemExit("schema should reject incomplete items")
except Exception as e: assert "title" in str(e)

# --- the Fetch.ai models must match the API schema exactly (needs uagents)
try:
    import discover_models as M
except ImportError:
    print("(skipped agent schema check: uagents not installed)")
else:
    for a_, m_ in ((F.FeedItem, M.FeedItem), (F.FeedRequest, M.FeedRequest), (F.FeedResponse, M.FeedResponse)):
        assert list(a_.model_fields) == list(m_.__fields__), a_.__name__ + " drifted from discover_models.py"
    M.FeedResponse(**F.get_feed("projects", ["ai"], 2)); M.FeedRequest(kind="papers")
print("PASS: structured schema, sample fallback, formats, validation, parsers and agent-model sync")
