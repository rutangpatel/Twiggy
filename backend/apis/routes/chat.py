import json
import logging
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from langchain_core.messages import HumanMessage, ToolMessage
from openrouter.errors import TooManyRequestsResponseError
from apis.graph import build_graph
from apis.routes.auth import get_current_user
from apis.schema import Chat
from database_config.database import get_pool

chat_router = APIRouter(tags = ["chat"])
logger = logging.getLogger(__name__)

def event(type, **data):
    return f"data: {json.dumps({'type': type, **data}, ensure_ascii = False)}\n\n"

async def stream_reply(body, token, profile, state):
    config = {
        "configurable": {"thread_id": f"{token['user_id']}:{body.chat_id}"},
        "recursion_limit": 25
    }
    input_tokens = 0
    output_tokens = 0
    try:
        graph = await build_graph(token, profile, state.checkpointer, state.store)
        messages = [HumanMessage(body.prompt)]

        # If the last reply was cut off during a tool call, close that call or the model rejects the history
        history = (await graph.aget_state(config)).values.get("messages", [])
        if history and history[-1].type == "ai":
            messages = [
                ToolMessage("Interrupted, result unknown", tool_call_id = call["id"], name = call["name"])
                for call in history[-1].tool_calls
            ] + messages

        async for mode, data in graph.astream({"messages": messages}, config, stream_mode = ["messages", "updates"]):
            if mode == "messages":
                chunk, metadata = data
                if metadata["langgraph_node"] == "genie" and chunk.text:
                    yield event("text", text = chunk.text)
                continue
            for update in data.values():
                for message in update["messages"]:
                    if message.type == "tool":
                        yield event("tool_result", id = message.tool_call_id, name = message.name, ok = message.status == "success", result = message.text)
                    else:
                        if message.usage_metadata:
                            input_tokens += message.usage_metadata["input_tokens"]
                            output_tokens += message.usage_metadata["output_tokens"]
                        for call in message.tool_calls:
                            yield event("tool_call", id = call["id"], name = call["name"], args = call["args"])
        yield event("done", input_tokens = input_tokens, output_tokens = output_tokens)
    except TooManyRequestsResponseError:
        logger.warning("Model rate limit reached")
        yield event("error", text = "Genie is busy right now. Please try again in a minute.", busy = True)
    except Exception:
        logger.exception("Chat failed")
        yield event("error", text = "Something went wrong. Please try again.")

@chat_router.post("")
async def chat(body: Chat, request: Request, token = Depends(get_current_user)):
    async with get_pool().acquire() as conn:
        user = await conn.fetchrow(
            "SELECT city, diet, allergens, budget, \
                (SELECT MAX(id) FROM twiggy.orders WHERE user_id = $1) AS latest_order \
            FROM twiggy.profiles WHERE id = $1", token["user_id"]
        )
    if user is None:
        raise HTTPException(status_code = 401, detail = "Could not validate user")

    profile = {
        **user,
        "allergens": ", ".join(user["allergens"]) or "none",
        "latest_order": user["latest_order"] or "none"
    }
    return StreamingResponse(stream_reply(body, token, profile, request.app.state), media_type = "text/event-stream")
