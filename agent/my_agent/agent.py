from typing import Literal, TypedDict

from langchain.embeddings import init_embeddings
from langgraph.graph import END, START, StateGraph
from my_agent.utils.nodes import (
    email_agent,
    general_query,
    llm_call_router,
    route_decision,
    should_continue,
    tool_node,
)
from my_agent.utils.state import AgentState


# Define the config
class GraphConfig(TypedDict):
    model_name: Literal["openai"]


# Create store with semantic search enabled
embeddings = init_embeddings("openai:text-embedding-3-small")

# Define a new graph
workflow = StateGraph(AgentState, config_schema=GraphConfig)
workflow.add_node("general_query", general_query)
workflow.add_node("llm_call_router", llm_call_router)
workflow.add_node("email_agent", email_agent)
workflow.add_node("action", tool_node)

workflow.add_edge(START, "llm_call_router")
workflow.add_conditional_edges(
    "llm_call_router",
    route_decision,
    {  # Name returned by route_decision : Name of next node to visit
        "general_query": "general_query",
        "email_agent": "email_agent",
    },
)
workflow.add_conditional_edges(
    "email_agent",
    should_continue,
    {
        "continue": "action",
        "end": END,
    },
)
workflow.add_edge("action", "email_agent")

graph = workflow.compile()
