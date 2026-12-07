from pydantic import BaseModel, ConfigDict, Field

# Allow only letters, numbers, underscores, and hyphen in merchant_id
# This completely blocks space, newlines, quotes and prompt-injection text
# From over sneaking into your LLM prompts through the merchant_id filed.
# pattern=r"^[a-zA-Z0-9_-]+$" is a regex where ^ = start of string, $ = end of string, and [a-zA-Z0-9_-]+ = one or more safe identifier characters. 
# The r"..." prefix makes it a raw string so backslashes aren't misinterpreted by Python.
MERCHANT_ID_PATTERN = r"^[a-zA-Z0-9_-]+$"

class TicketRequest(BaseModel):
    """Validated data contract for POST /api/tickets."""

    # Automatically strip leading/trailing whitespace from all string fields
    # BEFORE min_length, max_length, and pattern checks run.
    # Result: whitespace-only strings like "  " become "" and fail min_length=1!
    # Tells Pydantic v2 to strip leading/trailing spaces and newlines on every string field first, before enforcing min_length or pattern. Without it, "   " would have length 3 and sneak past min_length=1.
    model_config = ConfigDict(str_strip_whitespace=True)

    # he ... (Ellipsis) as the first argument to Pydantic's Field() means "this field is required (no default value)."
    merchant_id: str = Field(
        ...,
        min_length = 1,
        max_length = 64,
        pattern = MERCHANT_ID_PATTERN,
        description = "Unique merchant identifier(letters, digits, _ or - only)"
    )

    issue_text: str = Field(
        ...,
        min_length = 1,
        max_length = 2000,
        description = "Merchant support issue description(1 to 2000 characters)"
    )