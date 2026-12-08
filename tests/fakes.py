from typing import Any


class FakeResponse:
    """Mimics a LangChain AIMessage object (just needs a .content attribute)."""

    def __init__(self, content: Any):
        self.content = content


class FakeLLM:
    """Deterministic fake LLM shared by both offline pytest tests and CI smoke tests.

    Dispatches strictly on `config["metadata"]["node"]`, so rewriting prompts
    or moving policies into RAG documents never breaks unit or CI tests.
    """

    def __init__(self, category_to_return: str):
        self.category_to_return = category_to_return
        # Records every node that invokes the LLM
        # Lets tests prove escalation_node never triggers a second LLM call
        self.called_nodes: list[str] = []

    def invoke(self, prompt: str, config: dict[str, Any] | None = None) -> FakeResponse:
        # `(config or {})` safely converts None into {} so .get() never crashes
        node = (config or {}).get("metadata", {}).get("node")
        if node is not None:
            self.called_nodes.append(node)

        if node == "router_node":
            return FakeResponse(self.category_to_return)
        if node == "billing_node":
            return FakeResponse("MOCK_BILLING_RESOLUTION")
        if node == "tech_node":
            return FakeResponse("MOCK_TECH_RESOLUTION")
        raise ValueError(f"Unexpected node in FakeLLM.invoke: {node!r}")