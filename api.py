"""Optional HTTP API for the Discover feed. Run: uvicorn api:app --port 8000   (docs at /docs)"""
from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
import feed

app = FastAPI(title="Discover Feed API", description="Recent arXiv papers and GitHub projects in one fixed, typed structure.")


@app.get("/")
def root():
    return {"name": "discover-feed-agent", "try": "/feed?kind=papers&topic=robotics", "schema": "/feed/schema", "docs": "/docs"}


@app.get("/feed", response_model=feed.FeedResponse)
def get_feed(kind: str = "papers", topic: str = "ai", limit: int = 8, format: str = "json"):
    """topic may be comma-separated (ai,robotics). format: json (default), jsonl or csv."""
    if kind not in feed.KINDS:
        raise HTTPException(422, "kind must be papers or projects")
    if format not in ("json", "jsonl", "csv"):
        raise HTTPException(422, "format must be json, jsonl or csv")
    f = feed.get_feed(kind, feed.clean_topics(topic), max(1, min(limit, 20)))
    if format == "csv":
        return PlainTextResponse(feed.to_csv(f), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=discover.csv"})
    if format == "jsonl":
        return PlainTextResponse(feed.to_jsonl(f), media_type="application/x-ndjson; charset=utf-8")
    return f


@app.get("/feed/schema")
def schema():
    """JSON Schema describing every item."""
    return feed.FeedResponse.model_json_schema()
