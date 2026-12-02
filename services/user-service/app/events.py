"""Publishing events to RabbitMQ, so other services learn about changes without calling us."""
import json

import pika

EXCHANGE = "outlift.events"


class RabbitPublisher:
    def __init__(self, url: str, exchange: str = EXCHANGE):
        self._url = url
        self._exchange = exchange

    def publish(self, routing_key: str, payload: dict) -> None:
        # One short connection per event: simple and good enough for our traffic.
        connection = pika.BlockingConnection(pika.URLParameters(self._url))
        try:
            channel = connection.channel()
            # Topic exchange: consumers subscribe to patterns such as "user.*".
            channel.exchange_declare(exchange=self._exchange, exchange_type="topic", durable=True)
            channel.basic_publish(
                exchange=self._exchange,
                routing_key=routing_key,
                body=json.dumps(payload).encode(),
                # delivery_mode=2: RabbitMQ writes the message to disk, so it survives a broker restart.
                properties=pika.BasicProperties(content_type="application/json", delivery_mode=2),
            )
        finally:
            connection.close()


def publish(routing_key: str, payload: dict) -> None:
    """Publishes with the publisher configured on the current app (real RabbitMQ, or a fake in tests)."""
    from flask import current_app

    current_app.config["EVENT_PUBLISHER"].publish(routing_key, payload)
