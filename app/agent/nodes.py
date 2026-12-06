from app.agent.llm import LLMClient
from app.agent.prompts import (
    build_billing_prompt,
    build_router_prompt,
    build_tech_prompt,
)
from app.agent.state import TicketState


def extract_text(response) -> str:
    """Handles both Gemini block-list reponses and plain string responses."""
    content = response.content
    # Safely grab response.content; if someone accidentally passes a raw string/none
    # getattr falls back to 'response'itself instead of crashing with AttributeError.
    # getattr(response, "content", response): Python's safe attribute lookup. It tries to read response.content; if response doesn't have a .content attribute, it returns the third argument (response) instead of throwing AttributeError.
    content = getattr(response, "content", response)

    # Edge case 1: LLM returned None
    # if Gemini returned content=None, str(None) produced the literal string "None"—which would get stored as the merchant's resolution! Returning "" prevents fake "None" text from leaking to users.
    if content is None:
        return ""
    
    # Edge case 2: Standard plain string response (FakeLLM and many chatbots)
    if isinstance(content, str):
        return content.strip()

    # Edge case 3: structured list of content blocks
    if isinstance(content, list):
        text_parts: list[str] = []
        for block in content:
            # sub case 3a: List of plain strings like["Hello", "world"]
            if isinstance(block, str):
                cleaned = block.strip()
                if cleaned:
                    text_parts.append(cleaned)
            # sub case 3b: List of dicts like [{"type": "thinking", ...}]
            elif isinstance(block, dict):
                # dict.get("key") instead of dict["key"]: Square brackets (block["text"]) crash with KeyError if the key is missing. .get("text") safely returns None instead, letting us inspect it calmly with an if check.
                block_type = block.get("type")
                if block_type is not None and block_type != "text":
                    continue
                # Safely look up "text" using .get() so missing keys never raise KeyError
                text = block.get("text")
                if isinstance(text, str) and text.strip():
                    text_parts.append(text.strip())

        # Join all found text blocks cleanly (returns "" if the list was empty)
        return "\n".join(text_parts)

    # Fallback: Convert any unexpected type safely to string
    return str(content).strip()
    
# conditional edge logic: either biiling_node or tech_node
def router_decision(state: TicketState):
    if "BILLING" in state["category"].upper():
        return "billing_node"
    else:
        return "tech_node"

def make_router_node(model: LLMClient):
    """Factory that returns a LangGraph router_node bound to the injected LLM."""

    # Because router_node is defined inside make_router_node(model), it captures
    # 'model' via a closure no global LLM needed.
    def router_node(state: TicketState) -> dict:
        prompt = build_router_prompt(state["issue_text"])
        response = model.invoke(prompt)
        return {"category": extract_text(response)}

    return router_node

def make_billing_node(model: LLMClient):
    """Factory that returns a LangGaph billing_node bound to the injected LLM."""

    def billing_node(state: TicketState) -> dict:
        prompt = build_billing_prompt(state["merchant_id"], state["issue_text"])
        response = model.invoke(prompt)
        return {"resolution": extract_text(response)}

    return billing_node

def make_tech_node(model: LLMClient):
    def tech_node(state: TicketState) -> dict:
        prompt = build_tech_prompt(state["merchant_id"], state["issue_text"])
        response = model.invoke(prompt)
        return {"resolution": extract_text(response)}

    return tech_node