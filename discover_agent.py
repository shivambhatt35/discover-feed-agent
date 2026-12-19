"""Fetch.ai Discover agent: fetches recent arXiv papers / GitHub projects and answers in a typed, structured format.

Three ways to talk to it:
  1. Agent to agent: send a FeedRequest (uAgents query); it replies with a FeedResponse.
  2. HTTP:           POST /discover  with {"kind":"papers","topics":["robotics"],"limit":5}
  3. Chat protocol:  send "discover papers robotics" (works from Agentverse / ASI:One); it replies with JSON.

Run:  DISCOVER_SEED=<secret> python discover_agent.py        (optional: DISCOVER_PORT, AGENT_ENDPOINT)
The data is public, so anyone may ask. No account or API key is needed.
"""
import os, json, asyncio
from datetime import datetime, timezone
from uuid import uuid4
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import ChatMessage, ChatAcknowledgement, TextContent, EndSessionContent, chat_protocol_spec
from feed import KINDS, clean_topics, get_feed
from discover_models import FeedItem, FeedRequest, FeedResponse

kwargs = {"name": "discover-feed", "seed": os.environ["DISCOVER_SEED"], "port": int(os.getenv("DISCOVER_PORT", "8010"))}
if os.getenv("AGENT_ENDPOINT"):
    kwargs["endpoint"] = [os.environ["AGENT_ENDPOINT"]]
agent = Agent(**kwargs)


async def answer(req: FeedRequest) -> FeedResponse:
    kind = req.kind if req.kind in KINDS else "papers"
    # the fetch uses blocking HTTP, so keep it off the agent's event loop
    data = await asyncio.to_thread(get_feed, kind, clean_topics(req.topics), max(1, min(req.limit, 20)))
    return FeedResponse(**data)


@agent.on_event("startup")
async def hello(ctx: Context):
    ctx.logger.info(f"Discover agent address: {agent.address}")


@agent.on_query(model=FeedRequest, replies={FeedResponse})
async def on_query(ctx: Context, sender: str, req: FeedRequest):
    await ctx.send(sender, await answer(req))


@agent.on_rest_post("/discover", FeedRequest, FeedResponse)
async def on_rest(ctx: Context, req: FeedRequest) -> FeedResponse:
    return await answer(req)


proto = Protocol(spec=chat_protocol_spec)


def parse(text: str) -> FeedRequest:
    """'discover papers robotics security' -> kind=papers, topics=[robotics, security]"""
    words = text.lower().replace("discover", "", 1).split()
    kind = next(("papers" if w.startswith("paper") else "projects" for w in words if w.startswith(("paper", "project"))), "papers")
    topics = [w for w in words if not w.startswith(("paper", "project"))]
    return FeedRequest(kind=kind, topics=topics or ["ai"], limit=5)


def reply(text: str) -> ChatMessage:
    return ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(), content=[TextContent(type="text", text=text), EndSessionContent(type="end-session")])


@proto.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    text = " ".join(c.text for c in msg.content if isinstance(c, TextContent)).strip()
    if not text:
        return
    try:
        data = await answer(parse(text))
        await ctx.send(sender, reply(json.dumps(data.dict(), ensure_ascii=False, indent=2)))
    except Exception:
        await ctx.send(sender, reply('{"error":"Feed temporarily unavailable"}'))


@proto.on_message(ChatAcknowledgement)
async def ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(proto, publish_manifest=True)
if __name__ == "__main__":
    print("Agent address:", agent.address, flush=True)
    agent.run()
