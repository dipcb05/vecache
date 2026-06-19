from app.celery_app import celery_app


@celery_app.task(name="app.tasks.vector_tasks.persist_semantic_cache")
def persist_semantic_cache(payload: dict) -> dict:
    return {"status": "accepted", "payload": payload}
