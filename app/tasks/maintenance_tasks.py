from app.celery_app import celery_app


@celery_app.task(name="app.tasks.maintenance_tasks.delete_expired_entries")
def delete_expired_entries() -> dict:
    return {"status": "accepted"}
