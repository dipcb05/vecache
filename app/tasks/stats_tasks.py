from app.celery_app import celery_app


@celery_app.task(name="app.tasks.stats_tasks.record_stats")
def record_stats(payload: dict) -> dict:
    return {"status": "accepted", "payload": payload}
