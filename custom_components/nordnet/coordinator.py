"""Poll portfolio values with an explicitly approved Nordnet session."""
from datetime import timedelta
import asyncio
import logging

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN, UPDATE_MINUTES
from .portfolio import aggregate, one_account
from .qr_client import LoginExpired, NordnetError
from .session import SessionMaintenance

_LOGGER = logging.getLogger(__name__)


class Coordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, client):
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry,
                         update_interval=timedelta(minutes=UPDATE_MINUTES))
        self.client = client
        self.accounts = set(entry.data["accounts"])
        self._session_lock = asyncio.Lock()
        self._keepalive_task = None
        self._maintenance = SessionMaintenance(client, self._session_lock, self.async_request_refresh)

    def async_start_keepalive(self):
        if self._keepalive_task is None or self._keepalive_task.done():
            self._keepalive_task = self.hass.async_create_background_task(
                self._maintenance.run(), 'Nordnet session maintenance')

    async def async_stop_keepalive(self):
        if self._keepalive_task is not None:
            self._keepalive_task.cancel()
            try:
                await self._keepalive_task
            except asyncio.CancelledError:
                pass
            self._keepalive_task = None

    async def _async_update_data(self):
        async with self._session_lock:
            return await self._async_read_portfolio()

    async def _async_read_portfolio(self):
        try:
            # Normal session verification while actively refreshing the card.
            # Any expiry requires user-approved pairing again.
            await self.client.verify()
            records = await self.client.accounts()
            values = []
            found = set()
            for record in records:
                # Session IDs can change between logins. Match account numbers.
                number = str(record.get("accno", record.get("account_number", "")))
                if number not in self.accounts:
                    continue
                account_id = record.get("accid", record.get("account_id"))
                if account_id is None:
                    raise ValueError("Missing account identifier")
                found.add(number)
                info = await self.client.account_info(account_id)
                try:
                    transactions = await self.client.transactions_today(account_id)
                except LoginExpired:
                    raise
                except NordnetError:
                    transactions = None
                values.append(one_account(info, transactions))
            if found != self.accounts:
                raise ValueError("A configured account is no longer returned")
            return {"currencies": aggregate(values), "updated_at": dt_util.utcnow().isoformat()}
        except LoginExpired as err:
            raise ConfigEntryAuthFailed("Approve a new Nordnet QR login") from err
        except (NordnetError, ValueError, KeyError, TypeError) as err:
            raise UpdateFailed("Nordnet portfolio data is temporarily unavailable") from err
