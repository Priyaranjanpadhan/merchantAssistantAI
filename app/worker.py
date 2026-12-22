import json
from functools import lru_cache

from rq import Worker

from app.agent import build_support_agent
from app.config import settings
from app.redis_client import get_redis_conn


# @lru_cache(maxsize=1) builds the compiled langgraph agent once on the worker's first job, then reuses that exact instance for future ticket in this process.
# Because it lives inside a function, nothing still runs at import time.
@lru_cache(maxsize=1)
def get_support_agent():
    """Return a lazily initialized, process wide compiled LangGraph agent."""
    return build_support_agent()

# maybe you think why can't we just write get_redis_conn in parameter(), but that would trigger function call as soon as python reaches there.
# Python would try to connect to Redis at the moment worker.py is imported defeating out entire lazy initialization goal. 
# Using =None + if ... is not None else ... delays creating Redis/Gemini until the function is actually called. 
def process_tickets(ticket_id: str, merchant_id: str, issue_text: str, agent=None, redis_conn=None):
    # printing so that we can see whose ticket was going on.
    print(f"Processing ticket {ticket_id} for {merchant_id}.....")

    # If a test passed a fake agent, use it: otherwise BUILD the real agent!
    support_agent = agent if agent is not None else get_support_agent()

    # If a test passed fakeredis, use it; otherwise CONNECT to a real redis.
    redis_client = redis_conn if redis_conn is not None else get_redis_conn()

    # creating the initial state so that we can send it to support_agent as TicketState
    initial_state = {
        "ticket_id": ticket_id, 
        "merchant_id" : merchant_id, 
        "issue_text": issue_text
    }

    # Invoke the LangGraph multi-agent workflow.
    result = support_agent.invoke(initial_state)

    # save result into redis as a json style not the dictionary.
    # we saved it, so that we can use this to display in the main terminal, when the main terminal asks for this key, is it ready, if it is ready we will send it and if not we will make them wait.
    # we are putting a 1-hour safety expiration, if the client didn't fetch during that time, we will delete the data so memory leak can't happen.
    result["status"] = "completed" # Mark status as completed and save in Redis
    redis_client.set(f"result:{ticket_id}", json.dumps(result), ex=settings.result_ttl_seconds)

    print(f"Ticket {ticket_id} resolved under category: {result['category']}")
    return result

def run_worker() -> None:
    """Validate config, preload the cached agent, and start the RQ worker."""
    # Fail fast at startup if GEMINI_API_KEY is missing (not on the first customer ticket).
    settings.require_gemini_api_key()
    # Warm up the compiled LangGraph agent once before RQ begins handling jobs
    get_support_agent()

    worker = Worker([settings.queue_name], connection=get_redis_conn())
    worker.work()

if __name__ == "__main__":
    run_worker()