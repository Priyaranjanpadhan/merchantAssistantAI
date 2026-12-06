from typing import TypedDict


class TicketState(TypedDict):
    """Shared state dictionary passed from node to node inside LangGraph"""

    # Input fields supplied when a ticket enters the graph
    ticket_id : str
    merchant_id : str
    issue_text : str

    # Output fields filled in step by step by router node and resolution nodes
    category : str
    resolution : str
