from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langgraph.graph import END, START, StateGraph

from app.agent.nodes import (
    make_billing_node,
    make_router_node,
    make_tech_node,
    router_decision,
)
from app.agent.state import TicketState
from app.config import settings


class MockResponse:
    """Minimal response wrapper that mimics the LangChain's AImessage(.content attr)"""
    def __init__(self, content: str):
        self.content = content

class MockCILLM:
    """Deterministic stub LLM used ONLY when USE_MOCK_LLM=true during CI smoke tests."""
    def invoke(self, prompt: str) -> MockResponse:
        # Router node asks to classify -> return a valid category
        if "Classify the merchant issue" in prompt:
            return MockResponse("TECHNICAL")
        # Resolution node asks for a reply -> return a predictable smoke-test string
        return MockResponse("CI smoke test resolution: worker and agent pipeline healthy.")

def get_default_llm():
    # If CI enabled stub mode via USE_MOCK_LLM=true, return the offline stub
    # instead of trying to authenticate with Google Gemini usina a dummy key.
    if settings.use_mock_llm:
        return MockCILLM()
    load_dotenv()
    # it's not needed as we already have the load_dotenv, init_chat_model can fetch from the .env file/
    # os.environ["GOOGLE_API_KEY"] = os.getenv("GEMINI_API_KEY")

    # as the error is 503, it's temporary and not a bug in code so need to fix it gracefully.
    # In production backend engineering, the graceful way to handle 503/504 errors on a flagship LLM is MODEL FALLBACK(.with_fallbacks())
    primary_model = init_chat_model(
        settings.primary_model,
        timeout=settings.llm_timeout,
        max_retries = settings.llm_max_retries
    )
    backup_model = init_chat_model(
        settings.backup_model,
        timeout=settings.llm_timeout,
        max_retries=settings.llm_max_retries
    )
    return primary_model.with_fallbacks([backup_model])

def build_support_agent(llm=None):
    model = llm if llm is not None else get_default_llm()

    # initialize the graph with out TicketState schema
    builder = StateGraph(TicketState)

    # Registering the nodes in graph: builder.add_node("node_name", function_name)
    builder.add_node("router_node", make_router_node(model))
    builder.add_node("billing_node", make_billing_node(model))
    builder.add_node("tech_node", make_tech_node(model))
    
    # Connect START to the router.
    builder.add_edge(START, "router_node")
    # add the conditional edge after router_node
    builder.add_conditional_edges("router_node", router_decision)
    # connect the sub-agents to END so the workflow finishes.
    builder.add_edge("billing_node", END)
    builder.add_edge("tech_node", END)
    
    # Compile the graph into an executable agent.
    return builder.compile()

if __name__ == "__main__":
    # Run manually with: python3 -m app.agent.graph
    agent = build_support_agent()
    test_tickets = {
        "ticket_id": "test_101",
        "merchant_id": "gyana",
        "issue_text": "payment server is down."
    }
    result = agent.invoke(test_tickets)
    print("CATEGORY:", result["category"])
    print("RESOLUTION:", result["resolution"])