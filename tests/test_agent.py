from app.agent import build_support_agent, extract_text, router_decision


class FakeResponse:
    """Mimics a LangChain AIMessage object(just needs a .content attribute)"""
    def __init__(self, content):
        self.content = content

class FakeLLM:
    """
    A deterministic fake LLM for unit testing.
    - When asked to classify, it returns whatever category we configured.
    - When asked to resolve, it checks WHICH node's prompt arrived so our test proves the graph routed to the exact right node!
    """
    def __init__(self, category_to_return: str):
        self.category_to_return = category_to_return

    def invoke(self, prompt: str):
        if "Classify the merchant issue" in prompt:
            return FakeResponse(self.category_to_return)
        if "3 business days" in prompt:
            return FakeResponse("MOCK_BILLING_RESOLUTION")
        if "status page" in prompt:
            return FakeResponse("MOCK_TECH_RESOLUTION")
        raise ValueError(f"Unexpected prompt received: {prompt}")

# Test 1: Does extract_text handle both Gemini's list format and plain strings?
def test_extract_text_handles_both_formats():
    gemini_block_response = FakeResponse([{"type": "text", "text": " BILLING \n"}])
    plain_string_response = FakeResponse(" TECHNICAL ")

    assert extract_text(gemini_block_response) == "BILLING"
    assert extract_text(plain_string_response) == "TECHNICAL"

def test_extract_text_handles_multiblock_and_empty_responses():
    # Thinking block first, actual answer second (would have crashed content[0]["text"])
    thinking_plus_text = FakeResponse([
        {"type": "thinking", "thinking": "Customer mentions stuck settlement."},
        {"type": "text", "text": " BILLING \n"},
    ])
    # Multiple text blocks should be joined cleanly
    multi_text = FakeResponse([
        {"type": "text", "text": "Line 1"},
        {"type": "text", "text": "Line 2"},
    ])
    empty_list = FakeResponse([])
    none_response = FakeResponse(None)

    assert extract_text(thinking_plus_text) == "BILLING"
    assert extract_text(multi_text) == "Line 1\nLine 2"
    assert extract_text(empty_list) == ""
    assert extract_text(none_response) == ""

# Test 2: Does our pure routing function handle lowercase LLM output?
def test_router_decision_routes_correctly():
    assert router_decision({"category": "BILLING"}) == "billing_node"
    assert router_decision({"category": "billing issue"}) == "billing_node"
    assert router_decision({"category": "TECHNICAL"}) == "tech_node"
    assert router_decision({"category": "something unexpected"}) == "tech_node"

# Test 3: END-to-END langgraph flow for billing ticket
def test_agent_routes_billing_ticket():
    fake_agent = build_support_agent(llm=FakeLLM(category_to_return="BILLING"))
    result = fake_agent.invoke({
        "ticket_id": "test-001",
        "merchant_id": "gyana",
        "issue_text": "My 500rs settlement is stuck."
    })

    assert result["category"] == "BILLING"
    assert result["resolution"] == "MOCK_BILLING_RESOLUTION"

# Test 4: End to end langgraph flow for technical ticket
def test_agent_routes_technical_ticket():
    fake_agent = build_support_agent(llm=FakeLLM(category_to_return="TECHNICAL"))
    result = fake_agent.invoke({
        "ticket_id": "test-002",
        "merchant_id": "gyana",
        "issue_text": "Payment API is returning 500."
    })

    assert result["category"] == "TECHNICAL"
    assert result["resolution"] == "MOCK_TECH_RESOLUTION"