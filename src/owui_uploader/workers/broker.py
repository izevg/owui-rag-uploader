from taskiq_redis import ListQueueBroker

from owui_uploader.config import get_settings

settings = get_settings()
broker = ListQueueBroker(url=settings.redis_url, queue_name="owui_uploader_tasks")
