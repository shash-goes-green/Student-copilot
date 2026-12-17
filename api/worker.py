"""Single local scheduler. Redis carries only a periodic wake-up, never student data."""
from celery import Celery
from sqlalchemy.orm import Session

from database import engine
import greenhouse
import lever
from sync import process_next

app = Celery("student", broker="redis://redis:6379/0")
app.conf.update(
    task_ignore_result=True,
    worker_prefetch_multiplier=1,
    task_time_limit=180,
    beat_schedule={
        "check-sync-queue": {"task": "sync.next", "schedule": 3.0, "options": {"expires": 6}},
        "refresh-greenhouse": {"task": "jobs.greenhouse", "schedule": 6 * 3600,
                               "options": {"expires": 3600}},
        "refresh-lever": {"task": "jobs.lever", "schedule": 6 * 3600, "options": {"expires": 3600}},
    },
)


@app.task(name="sync.next")
def check_queue():
    with Session(engine()) as db:
        process_next(db)


@app.task(name="jobs.greenhouse")
def refresh_greenhouse():
    greenhouse.run()


@app.task(name="jobs.lever")
def refresh_lever():
    lever.run()
