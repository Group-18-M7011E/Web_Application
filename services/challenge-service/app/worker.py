"""RabbitMQ consumer of the challenge-service. Start with:  python -m app.worker

Runs as its own Kubernetes Deployment (same image as the API, different command), so the API and
the event processing can be restarted and scaled independently.
"""
import json
import logging
import os
import time

import pika

from . import create_app
from .events import handle_event
from .extensions import db

EXCHANGE = "outlift.events"
QUEUE = "challenge-service.events"
BINDINGS = ("user.*", "friendship.*")
RETRY_SECONDS = 5

log = logging.getLogger("challenge-worker")


def process_message(app, routing_key: str, body: bytes) -> bool:
    """Handles one message. Returns True to acknowledge it, False to put it back into the queue."""
    with app.app_context():
        try:
            handle_event(routing_key, json.loads(body))
            log.info("processed %s", routing_key)
            return True
        except (ValueError, KeyError, TypeError) as error:
            # Malformed event (bad JSON, missing field, unknown type): retrying would fail forever.
            db.session.rollback()
            log.error("dropping malformed %s event: %s", routing_key, error)
            return True
        except Exception:
            # Anything else (e.g. database briefly unreachable) is probably temporary: try again later.
            db.session.rollback()
            log.exception("failed to process %s, will retry", routing_key)
            return False


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = create_app()
    parameters = pika.URLParameters(os.environ["RABBITMQ_URL"])

    while True:  # reconnect loop: RabbitMQ may start later than the worker or restart
        try:
            connection = pika.BlockingConnection(parameters)
            channel = connection.channel()
            channel.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
            # Durable queue: events published while the worker is down wait here.
            channel.queue_declare(queue=QUEUE, durable=True)
            for pattern in BINDINGS:
                channel.queue_bind(queue=QUEUE, exchange=EXCHANGE, routing_key=pattern)
            channel.basic_qos(prefetch_count=10)

            def on_message(ch, method, properties, body):
                if process_message(app, method.routing_key, body):
                    ch.basic_ack(delivery_tag=method.delivery_tag)
                else:
                    time.sleep(RETRY_SECONDS)
                    ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)

            channel.basic_consume(queue=QUEUE, on_message_callback=on_message)
            log.info("waiting for events on queue %s", QUEUE)
            channel.start_consuming()
        except pika.exceptions.AMQPConnectionError as error:
            log.warning("RabbitMQ not reachable (%s), retrying in %s s", error, RETRY_SECONDS)
            time.sleep(RETRY_SECONDS)


if __name__ == "__main__":
    main()
