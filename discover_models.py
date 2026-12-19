"""Typed messages for the Fetch.ai Discover agent. Import these in your own agent to talk to it:

    from uagents.communication import send_sync_message
    from discover_models import FeedRequest, FeedResponse
    reply = await send_sync_message(DISCOVER_AGENT_ADDRESS, FeedRequest(kind="papers", topics=["robotics"], limit=5), response_type=FeedResponse)

uAgents models use an older pydantic than the dashboard API, so the schema in feed.py is mirrored here.
test_feed.py fails if the two ever drift apart.
"""
from typing import Optional
from uagents import Model


# uAgents models use an older pydantic than the dashboard API, so the schema in feed.py is mirrored here.
# test_feed.py fails if the two ever drift apart.
class FeedItem(Model):
    id: str
    kind: str
    source: str
    title: str
    summary: str
    url: str
    demo: Optional[str] = None
    topics: list[str] = []
    keywords: list[str] = []
    published: Optional[str] = None
    updated: Optional[str] = None
    authors: list[str] = []
    arxiv_id: Optional[str] = None
    owner: Optional[str] = None
    repo: Optional[str] = None
    stars: Optional[int] = None
    language: Optional[str] = None
    meta: str = ""
    sample: bool = False


class FeedRequest(Model):
    kind: str = "papers"
    topics: list[str] = ["ai"]
    limit: int = 8


class FeedResponse(Model):
    schema_version: str = "1"
    kind: str
    topics: list[str]
    source: str
    fetched_at: str
    count: int
    items: list[FeedItem]
