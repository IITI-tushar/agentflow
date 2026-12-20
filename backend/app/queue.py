# Redis job queue. The API pushes an execution id, a worker thread pops it.
# If Redis is not running we just start a thread instead (so the app still works).
import threading
import time
import redis
from app import config
from app.engine import run_execution


def _client():
    return redis.from_url(config.REDIS_URL, socket_connect_timeout=2)


def enqueue(execution_id: int):
    try:
        _client().rpush(config.QUEUE_NAME, execution_id)
    except redis.RedisError:
        print("Redis not available -> running in a thread instead")
        threading.Thread(target=run_execution, args=(execution_id,), daemon=True).start()


def worker_loop():
    """Runs forever in a background thread, started by main.py."""
    while True:
        try:
            item = _client().blpop(config.QUEUE_NAME, timeout=2)
            if item:
                run_execution(int(item[1]))
        except redis.RedisError:
            time.sleep(2)  # Redis down, try again later
