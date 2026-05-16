from asyncio import sleep

from taskiq import SimpleRetryMiddleware, TaskiqMessage, TaskiqMiddleware, TaskiqResult
import taskiq_fastapi
from taskiq_aio_pika import AioPikaBroker


broker = AioPikaBroker(
    url="amqp://guest:guest@localhost:5672//",
).with_middlewares(SimpleRetryMiddleware(default_retry_count=2))

taskiq_fastapi.init(broker, "main:main_app")
