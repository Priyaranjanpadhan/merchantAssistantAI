class FakeResponse:
    """Mimics a LangChain AIMessage object (just needs a .content attribute)."""

    def __init__(self, content):
        self.content = content


class FakeLLM:
    """Deterministic fake LLM shared by both offline pytest tests and CI smoke tests.

    - When asked to classify, returns whichever category we configured.
    - When asked to resolve, checks WHICH node's prompt arrived so tests prove
      the graph routed to the exact right node.
    """

    def __init__(self, category_to_return: str):
        self.category_to_return = category_to_return

    def invoke(self, prompt: str) -> FakeResponse:
        if "Classify the merchant issue" in prompt:
            return FakeResponse(self.category_to_return)
        if "3 business days" in prompt:
            return FakeResponse("MOCK_BILLING_RESOLUTION")
        if "status page" in prompt:
            return FakeResponse("MOCK_TECH_RESOLUTION")
        raise ValueError(f"Unexpected prompt received: {prompt}")