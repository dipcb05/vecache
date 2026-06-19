from celery import Celery

from app.config import get_settings


settings = get_settings()

celery_app = Celery(
    "vecache",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.task_default_queue = settings.celery_cache_queue
celery_app.conf.task_routes = {
    "app.tasks.cache_tasks.*": {"queue": settings.celery_cache_queue},
    "app.tasks.vector_tasks.*": {"queue": settings.celery_cache_queue},
    "app.tasks.stats_tasks.*": {"queue": settings.celery_stats_queue},
    "app.tasks.maintenance_tasks.*": {"queue": settings.celery_maintenance_queue},
}
