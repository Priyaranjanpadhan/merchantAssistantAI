from pydantic import BaseModel


class TicketRequest(BaseModel):
    merchant_id: str
    issue_text: str