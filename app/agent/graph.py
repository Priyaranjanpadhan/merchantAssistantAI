from langgraph.graph import END, START, StateGraph

from app.agent.llm import LLMClient, get_default_llm
from app.agent.nodes import (
    escalation_node,
    make_billing_node,
    make_router_node,
    make_tech_node,
    router_decision,
)
from app.agent.state import TicketState


def build_support_agent(llm: LLMClient | None = None):
    """Assemble and compile the LangGraph support workflow with an injected LLM."""
    # Use the caller's injected LLM (e.g., unit test FakeLLM), or ask the provider boundary
    model = llm if llm is not None else get_default_llm()

    # Initialize the graph with our TicketState schema
    builder = StateGraph(TicketState)

    # Create each node bound to 'model' and register it in the graph
    builder.add_node("router_node", make_router_node(model))
    builder.add_node("billing_node", make_billing_node(model))
    builder.add_node("tech_node", make_tech_node(model))
    builder.add_node("escalation_node", escalation_node)# as this is deterministic, it needs no LLM

    # Wire the execution path: START -> router -> (billing OR tech) -> END
    # explicitly documents all 3 legal exits from router_node so LangGraph can validate the graph structure upfront.
    builder.add_edge(START, "router_node")
    builder.add_conditional_edges(
        "router_node", 
        router_decision,{
            "billing_node": "billing_node",
            "tech_node": "tech_node",
            "escalation_node": "escalation_node"
        }
    )
    builder.add_edge("billing_node", END)
    builder.add_edge("tech_node", END)
    builder.add_edge("escalation_node", END)

    return builder.compile()


if __name__ == "__main__":
    # Run manually with: python -m app.agent.graph
    agent = build_support_agent()
    test_ticket = {
        "ticket_id": "test-101",
        "merchant_id": "gyana",
        "issue_text": "payment server is down.",
    }
    result = agent.invoke(test_ticket)
    print("CATEGORY:", result["category"])
    print("RESOLUTION:", result["resolution"])