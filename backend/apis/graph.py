from uuid import uuid4
from langchain_core.messages import SystemMessage, ToolMessage
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_core.messages.utils import count_tokens_approximately, trim_messages
from apis.state import OrderingState
from core.model import get_model
from core.config import setting
from langgraph.graph import StateGraph, START
from langchain_core.tools import tool
from langchain_mcp_adapters.client import MultiServerMCPClient
from core.prompt import GENIE_PROMPT

async def wait_for_yes(request, execute):
    """place_order runs only if the user has replied since that preview was shown."""
    call = request.tool_call
    if call["name"] != "place_order":
        return await execute(request)

    messages = request.state["messages"]
    last_reply = max(i for i, message in enumerate(messages) if message.type == "human")
    confirmation_id = str(call["args"].get("confirmation_id"))
    preview = next((
        i for i, message in enumerate(messages[:last_reply])
        if message.type == "tool" and message.name == "preview_order" and confirmation_id in str(message.content)
    ), None)
    if preview is None:
        return ToolMessage(
            "Not placed. Show the user this preview and wait for their yes in a new message.",
            tool_call_id = call["id"], name = call["name"], status = "error"
        )

    asked_again = any(
        message.type == "tool" and message.name == "place_order" and "confirm again" in str(message.content)
        for message in messages[preview:last_reply]
    )
    if not asked_again:
        # The API then refuses totals above 2000, so the user is always asked a second time
        call = {**call, "args": {**call["args"], "confirm_above_2000": False}}
    return await execute(request.override(tool_call = call))

async def build_graph(token, profile, checkpointer, store):
    client = MultiServerMCPClient({
        "twiggy":{
        "transport": "streamable_http",
        "url": setting.MCP_URL,
        "headers": {"Authorization": f"Bearer {token['token']}"}
        }
    })
    namespace = ("preferences", str(token["user_id"]))
    @tool
    async def save_preferences(preference: str):
        """Save a lasting food preference the user states, like 'does not like very spicy food'.
                Not for one-time requests, and never for allergies or diet."""
        await store.aput(namespace, str(uuid4()), {"text": preference})
        return "Saved"

    saved = await store.asearch(namespace, limit = 20)
    preferences = "; ".join(item.value["text"] for item in saved) or "None"
    tools = [*await client.get_tools(), save_preferences]

    llm = get_model().bind_tools(tools)
    system = SystemMessage(GENIE_PROMPT.format(**profile, preferences = preferences))

    async def genie(state: OrderingState):
        recent = trim_messages(
            state["messages"],
            strategy = "last",
            token_counter = count_tokens_approximately,
            max_tokens = 30000,
            start_on = "human",
            end_on = ("human", "tool")
        ) or state["messages"]
        return {"messages": [await llm.ainvoke([system, *recent])]}

    builder = StateGraph(OrderingState)
    builder.add_node(genie)
    builder.add_node(ToolNode(tools, handle_tool_errors = True, awrap_tool_call = wait_for_yes))

    builder.add_edge(START, "genie")
    builder.add_conditional_edges(
        "genie",
        tools_condition
    )
    builder.add_edge("tools", "genie")
    return builder.compile(checkpointer = checkpointer, store = store)
