"""Discover feed: short summaries of recent arXiv papers and GitHub projects.

Live sources are tried first; if they can't be reached the built-in sample cards
(sample_feed.json) are used.
Summaries are trimmed from each paper's abstract / project's description. They are
not AI-written.
"""
import csv, hashlib, io, json, re, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from pydantic import BaseModel as _Base   # discover_models.py mirrors these models for uAgents (older pydantic)

SCHEMA_VERSION = "2"


class FeedItem(_Base):
    """One paper or project, in a fixed shape. Fields that don't apply are null / empty."""
    id: str                            # stable: first 12 hex chars of sha1(url)
    kind: str                          # "papers" | "projects"
    source: str                        # "arxiv" | "github" | "sample"
    title: str
    summary: str                       # trimmed to ~60 words, not AI-written
    url: str
    demo: Optional[str] = None         # project homepage / demo, when listed
    topics: list[str] = []             # the topic(s) this item was found for
    keywords: list[str] = []           # arXiv categories or GitHub repo topics
    published: Optional[str] = None    # ISO date (a bare year for sample cards)
    updated: Optional[str] = None
    authors: list[str] = []            # papers
    arxiv_id: Optional[str] = None     # papers
    owner: Optional[str] = None        # projects
    repo: Optional[str] = None         # projects
    stars: Optional[int] = None        # projects
    language: Optional[str] = None     # projects
    year: Optional[int] = None         # from `published`, handy for sorting and filtering
    pdf_url: Optional[str] = None      # papers
    doi: Optional[str] = None          # papers, when the authors registered one
    primary_category: Optional[str] = None  # papers, e.g. "cs.RO"
    license: Optional[str] = None      # projects, SPDX id such as "MIT"
    forks: Optional[int] = None        # projects
    open_issues: Optional[int] = None  # projects
    archived: Optional[bool] = None    # projects
    summary_source: str = "abstract"   # "abstract" | "description" | "curated": where `summary` was trimmed from
    word_count: int = 0                # words in `summary`
    retrieved_at: str = ""             # UTC ISO 8601: when this record was built
    meta: str = ""                     # human-readable one-liner shown on cards
    sample: bool = False


class FeedRequest(_Base):
    kind: str = "papers"               # "papers" | "projects"
    topics: list[str] = ["ai"]
    limit: int = 8


class FeedResponse(_Base):
    schema_version: str = SCHEMA_VERSION
    kind: str
    topics: list[str]
    source: str                        # "live" | "sample"
    fetched_at: str                    # UTC, ISO 8601
    limit: int                         # the (capped) number of items asked for
    count: int
    warnings: list[str] = []           # e.g. why sample cards were returned instead of live data
    items: list[FeedItem]

KINDS = ("papers", "projects")
# topic -> (arXiv search query, GitHub search query)
TOPICS = {
    "ai": ("cat:cs.AI", "topic:artificial-intelligence"),
    "agents": ('all:"LLM agents" OR all:"multi-agent"', "topic:ai-agents"),
    "machine-learning": ("cat:cs.LG", "topic:machine-learning"),
    "robotics": ("cat:cs.RO", "topic:robotics"),
    "security": ("cat:cs.CR", "topic:security"),
    "health": ('all:"healthcare" OR all:"medical imaging"', "topic:healthcare"),
    "climate": ('all:"climate"', "topic:climate-change"),
    "data": ("cat:cs.DB", "topic:data-science"),
}
TTL = 900  # seconds a live result is cached
_cache = {}
ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV = "{http://arxiv.org/schemas/atom}"


def clean_topic(t):
    return re.sub(r"[^a-z0-9 .\-]", "", str(t).lower()).strip()[:40]


def clean_topics(value, default=("ai",), limit=5):
    """Accept a list or a comma-separated string; return up to `limit` safe topics."""
    parts = value if isinstance(value, (list, tuple)) else str(value or "").split(",")
    out = []
    for p in parts:
        p = clean_topic(p)
        if p and p not in out:
            out.append(p)
    return out[:limit] or list(default)


def summarise(text, max_words=60):
    """Whole sentences up to max_words; hard-trim with an ellipsis if the first is longer."""
    text = re.sub(r"\$[^$]*\$", "", text or "")
    text = re.sub(r"\s+", " ", text).strip()
    if len(text.split()) <= max_words:
        return text
    out = ""
    for s in re.split(r"(?<=[.!?])\s+", text):
        if len((out + " " + s).split()) > max_words:
            break
        out = (out + " " + s).strip()
    if out:
        return out
    return " ".join(text.split()[:max_words]).rstrip(",;:") + "…"


def _get(url, accept="*/*", timeout=6):
    req = urllib.request.Request(url, headers={"User-Agent": "DiscoverFeedAgent/1.0", "Accept": accept})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _id(url):
    return hashlib.sha1(url.encode()).hexdigest()[:12]


def parse_arxiv(xml_bytes):
    items = []
    for e in ET.fromstring(xml_bytes).findall(ATOM + "entry"):
        title = re.sub(r"\s+", " ", e.findtext(ATOM + "title", "")).strip()
        if not title:
            continue
        raw_id = e.findtext(ATOM + "id", "")
        link = next((l.get("href") for l in e.findall(ATOM + "link") if l.get("rel") == "alternate"), raw_id)
        authors = [a.findtext(ATOM + "name", "").strip() for a in e.findall(ATOM + "author")]
        who = (authors[0] + (" et al." if len(authors) > 1 else "")) if authors else "Unknown authors"
        published = (e.findtext(ATOM + "published", "") or "")[:10] or None
        m = re.search(r"abs/(.+?)(v\d+)?$", raw_id)
        items.append({"id": _id(link), "kind": "papers", "source": "arxiv", "title": title,
                      "summary": summarise(e.findtext(ATOM + "summary", "")), "url": link,
                      "published": published, "updated": (e.findtext(ATOM + "updated", "") or "")[:10] or None,
                      "authors": authors, "arxiv_id": m.group(1) if m else None,
                      "keywords": [c.get("term") for c in e.findall(ATOM + "category") if c.get("term")],
                      "primary_category": (e.find(ARXIV + "primary_category").get("term") if e.find(ARXIV + "primary_category") is not None else None),
                      "doi": e.findtext(ARXIV + "doi") or None,
                      "pdf_url": next((l.get("href") for l in e.findall(ATOM + "link") if l.get("title") == "pdf" or l.get("type") == "application/pdf"), None),
                      "meta": f"{who} · {published or ''}".strip(" ·")})
    return items


def parse_github(data):
    items = []
    for r in data.get("items", []):
        owner, _, repo = r["full_name"].partition("/")
        stars = int(r.get("stargazers_count") or 0)
        bits = [f"★ {stars:,}"] + ([r["language"]] if r.get("language") else []) + ["updated " + (r.get("pushed_at") or "")[:10]]
        demo = (r.get("homepage") or "").strip()
        items.append({"id": _id(r["html_url"]), "kind": "projects", "source": "github", "title": r["full_name"],
                      "summary": summarise(r.get("description") or "No description provided."), "url": r["html_url"],
                      "demo": demo if demo.startswith(("http://", "https://")) else None,
                      "published": (r.get("created_at") or "")[:10] or None, "updated": (r.get("pushed_at") or "")[:10] or None,
                      "owner": owner, "repo": repo, "stars": stars, "language": r.get("language"),
                      "forks": r.get("forks_count"), "open_issues": r.get("open_issues_count"), "archived": r.get("archived"),
                      "license": ((r.get("license") or {}).get("spdx_id") if (r.get("license") or {}).get("spdx_id") not in (None, "NOASSERTION") else None),
                      "keywords": list(r.get("topics") or []), "meta": " · ".join(bits)})
    return items


def normalise(item, kind, source, topics, retrieved_at=None):
    """Coerce any item dict (live or sample) into the fixed FeedItem shape."""
    d = {k: v for k, v in item.items() if k in FeedItem.model_fields}
    d.setdefault("kind", kind); d.setdefault("source", source)
    d.setdefault("id", _id(d["url"])); d["topics"] = d.get("topics") or list(topics)
    d["summary_source"] = {"arxiv": "abstract", "github": "description"}.get(source, "curated")
    d["word_count"] = len(d["summary"].split())
    d["retrieved_at"] = retrieved_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if source == "sample":
        d["sample"] = True
        if d["kind"] == "papers":
            d.setdefault("arxiv_id", d["url"].rsplit("/abs/", 1)[-1])
            d.setdefault("authors", [item.get("meta", "").split(" · ")[0]] if item.get("meta") else [])
            d.setdefault("published", item.get("meta", "").split(" · ")[-1] or None)
        else:
            d["owner"], _, d["repo"] = d["title"].partition("/")
    d["year"] = int(d["published"][:4]) if d.get("published") and d["published"][:4].isdigit() else None
    return FeedItem(**d).model_dump()


def fetch_live(kind, topic, limit):
    arx, gh = TOPICS.get(topic) or (f'all:"{topic}"', f"{topic} in:name,description,topics")
    if kind == "papers":
        q = urllib.parse.urlencode({"search_query": arx, "sortBy": "submittedDate", "sortOrder": "descending", "max_results": limit})
        items = parse_arxiv(_get("https://export.arxiv.org/api/query?" + q, "application/atom+xml"))
    else:
        since = (datetime.now(timezone.utc) - timedelta(days=365)).strftime("%Y-%m-%d")
        q = urllib.parse.urlencode({"q": f"{gh} pushed:>{since}", "sort": "stars", "order": "desc", "per_page": limit})
        items = parse_github(json.loads(_get("https://api.github.com/search/repositories?" + q, "application/vnd.github+json")))
    for i in items:
        i["topics"] = [topic]
    return items


def load_sample():
    return json.loads(Path(__file__).with_name("sample_feed.json").read_text(encoding="utf-8"))


def sample_items(kind, topics, limit):
    pool = [i for i in load_sample() if i["kind"] == kind]
    hit = [i for i in pool if set(i["topics"]) & set(topics)]
    return (hit or pool)[:limit]


def interleave(lists, limit):
    out, seen = [], set()
    for i in range(max((len(l) for l in lists), default=0)):
        for l in lists:
            if i < len(l) and l[i]["url"] not in seen:
                seen.add(l[i]["url"])
                out.append(l[i])
    return out[:limit]


def get_feed(kind="papers", topics=("ai",), limit=8):
    """Return a FeedResponse as a dict. `source` is "live" or "sample"; `warnings` says why if it is "sample"."""
    topics = clean_topics(topics)
    per = max(2, -(-limit // len(topics)))
    lists, warnings = [], []
    for t in topics:
        hit = _cache.get((kind, t))
        if hit and time.time() - hit[0] < TTL:
            lists.append(hit[1][:per]); continue
        try:
            items = fetch_live(kind, t, per)
            if not items:
                raise ValueError("no results")
            _cache[(kind, t)] = (time.time(), items)
            lists.append(items)
        except Exception as e:
            origin = "arXiv" if kind == "papers" else "GitHub"
            warnings.append(f"Live {origin} fetch failed for topic '{t}' ({type(e).__name__}); returned built-in sample cards instead.")
            break
    live = not warnings
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    raw = interleave(lists, limit) if live else sample_items(kind, topics, limit)
    items = [normalise(i, kind, i.get("source", "live") if live else "sample", topics, now) for i in raw]
    return FeedResponse(kind=kind, topics=topics, source="live" if live else "sample", fetched_at=now, limit=limit,
                        count=len(items), warnings=warnings, items=items).model_dump()


COLUMNS = ["id", "kind", "source", "title", "summary", "url", "pdf_url", "demo", "topics", "keywords", "published", "updated", "year",
           "authors", "arxiv_id", "doi", "primary_category", "owner", "repo", "stars", "forks", "open_issues", "language", "license",
           "archived", "summary_source", "word_count", "retrieved_at"]


def to_csv(feed):
    out = io.StringIO(); w = csv.writer(out); w.writerow(COLUMNS)
    for i in feed["items"]:
        w.writerow(["; ".join(i[c]) if isinstance(i[c], list) else ("" if i[c] is None else i[c]) for c in COLUMNS])
    return out.getvalue()


def to_jsonl(feed):
    return "\n".join(json.dumps(i, ensure_ascii=False) for i in feed["items"]) + "\n"


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Fetch papers or projects and save them in a structured format.")
    ap.add_argument("--kind", choices=KINDS, default="papers")
    ap.add_argument("--topic", default="ai", help="comma-separated, e.g. ai,robotics")
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument("--format", choices=("json", "jsonl", "csv"), default="json")
    ap.add_argument("--out", help="write to this file instead of printing")
    a = ap.parse_args()
    f = get_feed(a.kind, clean_topics(a.topic), max(1, min(a.limit, 20)))
    text = {"json": lambda: json.dumps(f, indent=2, ensure_ascii=False) + "\n", "jsonl": lambda: to_jsonl(f), "csv": lambda: to_csv(f)}[a.format]()
    Path(a.out).write_text(text, encoding="utf-8") if a.out else print(text, end="")
