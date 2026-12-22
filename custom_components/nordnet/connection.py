"""Own the Nordnet cookie jar without owning Home Assistant's connector."""
from homeassistant.const import EVENT_HOMEASSISTANT_CLOSE
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .qr_client import QRClient


class NordnetConnection(QRClient):
    def __init__(self, hass, market):
        # A reauthentication flow hands this connection to a reloaded entry.
        # Entry-scoped cleanup must not detach the new connection as the old
        # entry unloads. The shared connector remains owned by HA throughout.
        http = async_create_clientsession(hass, auto_cleanup=False, connector_owner=False)
        super().__init__(http, market)
        self._unsubscribe_shutdown = hass.bus.async_listen(EVENT_HOMEASSISTANT_CLOSE, self._on_shutdown)

    @callback
    def _on_shutdown(self, _event):
        self.close()

    @callback
    def close(self):
        self.clear()
        self.http.detach()
        if self._unsubscribe_shutdown is not None:
            self._unsubscribe_shutdown()
            self._unsubscribe_shutdown = None
