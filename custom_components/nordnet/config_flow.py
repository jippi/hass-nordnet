"""Local QR pairing; never ask for or persist a Nordnet password/token."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from typing import Any

import probatio as vol
from homeassistant.config_entries import ConfigFlow
from homeassistant.core import callback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.selector import QrCodeSelector, SelectSelector

from .const import DOMAIN
from .connection import NordnetConnection
from .qr_client import LoginExpired, NordnetError

_LOGGER = logging.getLogger(__name__)


class NordnetConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 5

    def __init__(self):
        self._market = "dk"
        self._client = None
        self._task = None
        self._accounts = []
        self._error = None
        self._handed_off = False
        self._cancel_cleanup = None
        self._qr_url = None

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            self._market = user_input["market"]
            await self.async_set_unique_id("nordnet_" + self._market)
            self._abort_if_unique_id_configured()
            return await self.async_step_qr()
        return self.async_show_form(step_id="user", data_schema=vol.Schema({
            vol.Required("market", default="dk"): SelectSelector({"options": [
                {"value": "dk", "label": "Danmark"}, {"value": "se", "label": "Sverige"},
                {"value": "no", "label": "Norge"}, {"value": "fi", "label": "Finland"},
            ]}),
        }))

    async def async_step_reauth(self, entry_data: Mapping[str, Any]):
        self._market = entry_data.get("market", "dk")
        return await self.async_step_qr()

    async def async_step_reauth_confirm(self, user_input=None):
        # Accept an already-open flow's old step without an empty confirmation.
        return await self.async_step_qr(user_input)

    async def async_step_reconfigure(self, user_input=None):
        self._market = self._get_reconfigure_entry().data["market"]
        return await self.async_step_qr()

    async def _poll_login(self):
        try:
            async with asyncio.timeout(205):
                while True:
                    await asyncio.sleep(2)
                    if await self._client.poll() == "signed":
                        records = await self._client.accounts()
                        self._accounts = [record for record in records if record.get("accno", record.get("account_number")) is not None]
                        if not self._accounts:
                            self._error = "no_accounts"
                        return
        except (LoginExpired, TimeoutError):
            self._error = "login_expired"
        except NordnetError as err:
            _LOGGER.warning('Nordnet pairing failed during approval: %s', err)
            self._error = "cannot_connect"
        except (ValueError, KeyError, TypeError):
            self._error = "cannot_connect"

    async def async_step_qr(self, user_input=None):
        errors = {}
        if self._task is not None and self._task.done():
            if self._error:
                # Explicit retry starts a new order; never replace one mid-approval.
                await self._close()
                return self.async_show_menu(step_id="retry", menu_options=["qr"],
                                            description_placeholders={"reason": self._error})
            return await self.async_step_accounts()
        if self._task is None:
            self._client = NordnetConnection(self.hass, self._market)
            try:
                self._qr_url = await self._client.start()
            except NordnetError as err:
                _LOGGER.warning('Nordnet QR generation failed: %s', err)
                await self._close()
                return self.async_show_menu(step_id="retry", menu_options=["qr"],
                                            description_placeholders={"reason": "cannot_connect"})
            self._error = None
            self._task = self.hass.async_create_background_task(self._poll_login(), "Nordnet QR pairing")
            # Abandoned completed flows must not retain an approved session.
            self._cancel_cleanup = async_call_later(self.hass, 300, self._discard)
        elif user_input is not None:
            errors["base"] = "not_approved"
        return self.async_show_form(step_id="qr", errors=errors, data_schema=vol.Schema({
            vol.Optional("qr_code"): QrCodeSelector({"data": self._qr_url, "scale": 5}),
        }))

    async def async_step_retry(self, user_input=None):
        return await self.async_step_qr()

    async def async_step_accounts(self, user_input=None):
        options = []
        for index, record in enumerate(self._accounts, 1):
            number = str(record.get("accno", record.get("account_number")))
            label = str(record.get("alias") or record.get("name") or f"Konto {index}")
            options.append({"value": number, "label": label})
        allowed = {item["value"] for item in options}
        errors = {}
        if user_input is not None:
            selected = user_input.get("accounts", [])
            if not selected or not set(selected) <= allowed:
                errors["base"] = "select_accounts"
            elif not self._client or not self._client._token:
                return self.async_abort(reason="login_expired")
            else:
                # Only stable account identifiers and market go to config storage.
                data = {"market": self._market, "accounts": selected}
                handoffs = self.hass.data.setdefault(DOMAIN, {}).setdefault("handoffs", {})
                previous = handoffs.pop(self._market, None)
                if previous is not None:
                    previous.close()
                handoffs[self._market] = self._client
                self._handed_off = True
                # If setup never consumes it, expire the in-memory handoff too.
                client = self._client
                async def expire_handoff(_now):
                    if handoffs.get(self._market) is client:
                        handoffs.pop(self._market)
                        client.close()
                async_call_later(self.hass, 120, expire_handoff)
                if self.source == "reauth":
                    return self.async_update_reload_and_abort(self._get_reauth_entry(), data=data)
                if self.source == "reconfigure":
                    return self.async_update_reload_and_abort(self._get_reconfigure_entry(), data=data)
                return self.async_create_entry(title="Nordnet " + self._market.upper(), data=data)
        return self.async_show_form(step_id="accounts", errors=errors, data_schema=vol.Schema({
            vol.Required("accounts", default=[item["value"] for item in options]): SelectSelector({"options": options, "multiple": True}),
        }))

    async def _close(self):
        if self._cancel_cleanup:
            self._cancel_cleanup()
            self._cancel_cleanup = None
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        if self._client and not self._handed_off:
            self._client.close()
        self._client = None

    @callback
    def _discard(self, _now=None):
        self.hass.async_create_task(self._close())

    @callback
    def async_remove(self):
        self._discard()
