from app.celery_app import celery_app


@celery_app.task(name="app.tasks.cache_tasks.persist_exact_cache")
def persist_exact_cache(payload: dict) -> dict:
    return {"status": "accepted", "payload": payload}
