"""Exercise the real HA flow and transport lifecycle when HA is installed."""
import aiohttp
import importlib.util
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

HAS_HA = importlib.util.find_spec('homeassistant') is not None
if HAS_HA:
    from homeassistant.const import EVENT_HOMEASSISTANT_CLOSE
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.selector import QrCodeSelector
    from custom_components.nordnet.connection import NordnetConnection
    from custom_components.nordnet.config_flow import NordnetConfigFlow
    from custom_components.nordnet.qr_client import NordnetError


@unittest.skipUnless(HAS_HA, 'Requires the Home Assistant test environment')
class HomeAssistantFlowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.hass = HomeAssistant(self.folder.name)
        self.connector = aiohttp.TCPConnector()
        self.sessions = []
        self.connections = []
        self.flow = None

        def make_http(hass, **kwargs):
            self.assertIs(hass, self.hass)
            self.assertIs(kwargs['connector_owner'], False)
            self.assertIs(kwargs['auto_cleanup'], False)
            http = aiohttp.ClientSession(connector=self.connector, connector_owner=False)
            self.sessions.append(http)
            return http
        self.factory = patch('custom_components.nordnet.connection.async_create_clientsession', side_effect=make_http)
        self.factory.start()

    async def asyncTearDown(self):
        if self.flow is not None:
            await self.flow._close()
        for connection in self.connections:
            connection.close()
        for http in self.sessions:
            http.detach()
        await self.connector.close()
        self.factory.stop()
        self.folder.cleanup()

    def create_flow(self):
        self.flow = NordnetConfigFlow()
        self.flow.hass = self.hass
        self.flow.handler = 'nordnet'
        self.flow.flow_id = 'test-flow'
        self.flow.context = {'source': 'reauth'}
        return self.flow

    def connection(self):
        connection = NordnetConnection(self.hass, 'dk')
        self.connections.append(connection)
        return connection

    async def test_reauthentication_opens_with_qr_selector(self):
        flow = self.create_flow()
        example = 'https://www.nordnet.dk/login/web/app?signing_nonce=example-only'
        with patch.object(NordnetConnection, 'start', new=AsyncMock(return_value=example)):
            result = await flow.async_step_reauth({'market': 'dk'})
        self.assertEqual(result['step_id'], 'qr')
        fields = list(result['data_schema'].schema.values())
        self.assertEqual(len(fields), 1)
        self.assertIsInstance(fields[0], QrCodeSelector)
        self.assertEqual(fields[0].config['data'], example)

    async def test_failed_start_offers_explicit_retry(self):
        flow = self.create_flow()
        with self.assertLogs('custom_components.nordnet.config_flow', level='WARNING'), \
             patch.object(NordnetConnection, 'start', new=AsyncMock(side_effect=NordnetError('Could not reach Nordnet'))):
            result = await flow.async_step_reauth({'market': 'dk'})
        self.assertEqual(result['step_id'], 'retry')
        self.assertEqual(str(result['type']), 'menu')
        self.assertFalse(self.connector.closed)

    async def test_old_confirmation_step_also_returns_qr(self):
        flow = self.create_flow()
        with patch.object(NordnetConnection, 'start', new=AsyncMock(return_value='https://www.nordnet.dk/login/web/app?signing_nonce=example-only')):
            result = await flow.async_step_reauth_confirm()
        self.assertEqual(result['step_id'], 'qr')
        self.assertIsInstance(next(iter(result['data_schema'].schema.values())), QrCodeSelector)

    async def test_retry_after_start_failure_can_generate_qr(self):
        flow = self.create_flow()
        results = [NordnetError('Temporary failure'), 'https://www.nordnet.dk/login/web/app?signing_nonce=example-only']
        with patch.object(NordnetConnection, 'start', new=AsyncMock(side_effect=results)):
            with self.assertLogs('custom_components.nordnet.config_flow', level='WARNING'):
                first = await flow.async_step_reauth({'market': 'dk'})
            second = await flow.async_step_retry()
        self.assertEqual(first['step_id'], 'retry')
        self.assertEqual(second['step_id'], 'qr')
        self.assertTrue(self.sessions[0].closed)
        self.assertFalse(self.sessions[1].closed)
        self.assertFalse(self.connector.closed)

    async def test_close_leaves_shared_connector_and_other_session_open(self):
        first = self.connection()
        second = self.connection()
        first.close()
        first.close()
        self.assertTrue(first.http.closed)
        self.assertFalse(second.http.closed)
        self.assertFalse(self.connector.closed)

    async def test_ha_shutdown_releases_our_session_only(self):
        connection = self.connection()
        self.hass.bus.async_fire(EVENT_HOMEASSISTANT_CLOSE)
        await self.hass.async_block_till_done()
        self.assertTrue(connection.http.closed)
        self.assertFalse(self.connector.closed)

    async def test_handed_off_connection_survives_flow_cleanup(self):
        flow = self.create_flow()
        connection = self.connection()
        flow._client = connection
        flow._handed_off = True
        await flow._close()
        self.assertFalse(connection.http.closed)
        self.assertFalse(self.connector.closed)
