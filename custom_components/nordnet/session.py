"""Maintain an approved session independently of portfolio polling."""
import asyncio
import logging
import time

from .const import SESSION_CHECK_SECONDS, SESSION_REFRESH_SECONDS
from .qr_client import LoginExpired, NordnetError

_LOGGER = logging.getLogger(__name__)


class SessionMaintenance:
    def __init__(self, client, lock, on_expired, *, clock=time.monotonic, sleep=asyncio.sleep):
        self.client = client
        self.lock = lock
        self.on_expired = on_expired
        self.clock = clock
        self.sleep = sleep

    async def run(self):
        next_refresh = 0
        while True:
            try:
                # Renewal and portfolio reads share the same lock so neither
                # uses a cookie snapshot from before a concurrent rotation.
                async with self.lock:
                    now = self.clock()
                    if now >= next_refresh:
                        await self.client.refresh_authorization()
                        next_refresh = now + SESSION_REFRESH_SECONDS
                    await self.client.verify()
            except LoginExpired:
                # Do not retry a rejected session or create a login order.
                await self.on_expired()
                return
            except NordnetError:
                _LOGGER.debug('Nordnet session maintenance temporarily unavailable')
            await self.sleep(SESSION_CHECK_SECONDS)
