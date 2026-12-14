"""Single local scheduler. Redis carries only a periodic wake-up, never student data."""
from celery import Celery
from sqlalchemy.orm import Session

from database import engine
from sync import process_next

app = Celery("student", broker="redis://redis:6379/0")
app.conf.update(
    task_ignore_result=True,
    worker_prefetch_multiplier=1,
    task_time_limit=180,
    beat_schedule={"check-sync-queue": {
        "task": "sync.next", "schedule": 3.0, "options": {"expires": 6},
    }},
)


@app.task(name="sync.next")
def check_queue():
    with Session(engine()) as db:
        process_next(db)
