def build_router_prompt(issue: str) -> str:
    return(
        "You are a support router. Classify the merchant issue into strictly one word: BILLING or TECHNICAL.\n"
        "Example 1: 'Check if my money got credited or not' -> BILLING\n"
        "Example 2: 'Payment server is down or API error' -> TECHNICAL\n"
        f"Issue to classify: {issue}\n"
        "Category:"
    )

def build_billing_prompt(merchant: str, issue: str) -> str:
    return(
        f"You are a professional billing support agent assisting merchant '{merchant}'"
        "Follow these policies to answer their issue:\n"
        "1. If money was deducted but didn't reach the receiver: Explain that we must wait 3 business days for bank settlement. If it still hasn't arrived after 3 days, we will process a full refund.\n"
        "2. If money was sent to the wrong person/account: Politely explain that completed transfers can't be reversed by us, and advise them to contact the recipient directly.\n"
        f"Merchant Issue: {issue}\n"
        f"Write a short, polite response directly to {merchant}.\n"
    )

def build_tech_prompt(merchant: str, issue: str) -> str:
    return(
        f"You are a professional technical support agent assisting merchant '{merchant}'\n"
        "Follow these policies to answer their issue:\n"
        "1. If the payment server is down/500 error: Explain to the merchant to check our status page and implement an automatic retry after 5 minutes.\n"
        "2. If their API key or webhook is failing: Explain to the merchant to verify their API secret key in the developer dashboard and check that their webhook URL is publicly accessible.\n"
        f"Merchant Issue: {issue}\n"
        f"Write a short, polite response directly to {merchant}.\n"
    )