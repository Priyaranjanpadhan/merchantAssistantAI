from rq import SimpleWorker

from app.agent.llm import set_llm_factory
from app.config import settings
from app.redis_client import get_redis_conn
from tests.fakes import FakeLLM


def main() -> None:
    """Boot an RQ worker wired to FakeLLM for end-to-end Docker CI smoke tests.

    This file lives inside tests/ (excluded by .dockerignore) and is mounted
    read-only ONLY by docker-compose.ci.yml—never shipped to AWS production.
    """
    # Swap the default LLM factory BEFORE starting the worker loop
    set_llm_factory(lambda: FakeLLM(category_to_return="TECHNICAL"))

    # SimpleWorker executes jobs in-process (no os.fork overhead) and listens
    # on the exact same Redis queue configured in app/config.py.
    worker = SimpleWorker(
        [settings.queue_name],
        connection=get_redis_conn(),
    )
    worker.work()


if __name__ == "__main__":
    main()