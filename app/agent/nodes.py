from app.agent.llm import LLMClient
from app.agent.prompts import (
    build_billing_prompt,
    build_router_prompt,
    build_tech_prompt,
)
from app.agent.state import TicketState

# Closed allowlist of categories that are permitted to enter automated LLM resolution nodes.
VALID_CATEGORIES = frozenset({"BILLING", "TECHNICAL"})

def extract_text(response) -> str:
    """Handles both Gemini block-list reponses and plain string responses."""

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

def normalize_category(raw_category: str) -> str:
    """ Strictly normalize classifier output to BILLING, TECHNICAL or UNCLASSIFIED.

    Fail-closed design:
    - Accepts clean case/punctuation variations(e.g: 'billing', 'category: TECHNICAL')
    - Rejects multi-word sentences, empty strings, or prompt-injected text by returning 'UNCLASSIFIED' instead of guessing with substring matching.
    """
    cleaned = raw_category.strip().upper()
    # startswith(prefix) returns True ONLY if the string begins with that exact text
    if cleaned.startswith("CATEGORY:"):
        # removeprefix(prefix) chops that EXACT whole prefix off the front
        cleaned = cleaned.removeprefix("CATEGORY:").strip()
    # Strip trailing punctuation like "BILLING.", or "TECHNICAL!" rstrip means to the right
    cleaned = cleaned.rstrip(".!:")

    if cleaned in VALID_CATEGORIES:
        return cleaned
    return "UNCLASSIFIED"
    
# conditional edge logic: either biiling_node or tech_node
def router_decision(state: TicketState) -> str:
    """Fail closed conditional edge: unrecognized categories always escalate safely."""
    category = normalize_category(state.get("category", ""))
    if category == "BILLING":
        return "billing_node"
    elif category == "TECHNICAL":
        return "tech_node"
    # Fail closed! Never silently dump unkown injected tickets into tech_node.
    return "escalation_node"

# This is fail-closed security: if the classifier couldn't confidently identify the ticket (or got tripped up by prompt injection), 
# sending that same suspicious ticket into another LLM call risks generating rogue promises. Returning a deterministic human-escalation message guarantees safe behavior and zero wasted tokens.
def escalation_node(state: TicketState) -> dict:
    """Deterministic fallback for unclassified or suspicious tickets.
    
    Intentionally does NOT call the LLM a second time this prevents hallucinated policies, 
    avoids wasting tokens, and blocks second stage prompt injection.
    """
    return{
        "category": "UNCLASSIFIED",
        "resolution": (
            f"Hello {state['merchant_id']}, we could not automatically classify your request. "
            "Your ticket has been escalated to a human support specialist who will follow up shortly."
        )
    }

def make_router_node(model: LLMClient):
    """Factory that returns a LangGraph router_node bound to the injected LLM."""

    # Because router_node is defined inside make_router_node(model), it captures
    # 'model' via a closure no global LLM needed.
    def router_node(state: TicketState) -> dict:
        prompt = build_router_prompt(state["issue_text"])
        # Pass calling node identify out of bond via LangChain's native config metadata
        response = model.invoke(prompt, config={"metadata": {"node": "router_node"}})
        return {"category": normalize_category(extract_text(response))}

    return router_node

def make_billing_node(model: LLMClient):
    """Factory that returns a LangGaph billing_node bound to the injected LLM."""

    def billing_node(state: TicketState) -> dict:
        prompt = build_billing_prompt(state["merchant_id"], state["issue_text"])
        response = model.invoke(prompt, config={"metadata": {"node": "billing_node"}})
        return {"resolution": extract_text(response)}

    return billing_node

def make_tech_node(model: LLMClient):
    def tech_node(state: TicketState) -> dict:
        prompt = build_tech_prompt(state["merchant_id"], state["issue_text"])
        response = model.invoke(prompt, config={"metadata": {"node": "tech_node"}})
        return {"resolution": extract_text(response)}

    return tech_node