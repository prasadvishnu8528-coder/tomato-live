import asyncio
import json
import logging

from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)

RIDER_NOTIFICATION_CHANNEL = "rider:notifications"


class RiderNotificationManager:
    def __init__(self):
        self.connections: dict[int, WebSocket] = {}
        self._lock = asyncio.Lock()

    async def connect(self, rider_id: int, websocket: WebSocket) -> None:
        await websocket.accept()

        async with self._lock:
            old_connection = self.connections.get(rider_id)

            if old_connection is not None:
                try:
                    await old_connection.close(code=4001)
                except (RuntimeError, WebSocketDisconnect):
                    logger.warning(
                        "Could not close previous connection for rider %s",
                        rider_id,
                    )

            self.connections[rider_id] = websocket

    async def disconnect(
        self,
        rider_id: int,
        websocket: WebSocket,
    ) -> None:
        async with self._lock:
            if self.connections.get(rider_id) is websocket:
                self.connections.pop(rider_id, None)

    async def send_to_rider(
        self,
        rider_id: int,
        message: dict,
    ) -> bool:
        async with self._lock:
            websocket = self.connections.get(rider_id)

        if websocket is None:
            return False

        try:
            await websocket.send_json(message)
            return True
        except (RuntimeError, WebSocketDisconnect):
            logger.warning(
                "WebSocket unavailable for rider %s",
                rider_id,
            )
            await self.disconnect(rider_id, websocket)
            return False


rider_notification_manager = RiderNotificationManager()


async def publish_rider_notification(
    redis,
    rider_id: int,
    message: dict,
) -> None:
    payload = json.dumps(
        {
            "rider_id": rider_id,
            "message": message,
        }
    )

    await redis.publish(RIDER_NOTIFICATION_CHANNEL, payload)


async def listen_for_rider_notifications(redis) -> None:
    while True:
        pubsub = redis.pubsub()

        try:
            await pubsub.subscribe(RIDER_NOTIFICATION_CHANNEL)
            logger.info("Rider notification listener started")

            async for event in pubsub.listen():
                if event["type"] != "message":
                    continue

                try:
                    payload = json.loads(event["data"])

                    await rider_notification_manager.send_to_rider(
                        int(payload["rider_id"]),
                        payload["message"],
                    )
                except (ValueError, KeyError, TypeError):
                    logger.exception("Invalid rider notification payload")

        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Rider notification listener failed")
            await asyncio.sleep(2)
        finally:
            await pubsub.aclose()