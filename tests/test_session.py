import asyncio
import importlib
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock

# Load the actual session module without importing Home Assistant's entrypoint.
name = 'nordnet_session_test_package'
package = types.ModuleType(name)
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'custom_components/nordnet')]
sys.modules[name] = package
session = importlib.import_module(name + '.session')


class MaintenanceTests(unittest.IsolatedAsyncioTestCase):
    def setup_runner(self, iterations):
        self.client = types.SimpleNamespace(refresh_authorization=AsyncMock(), verify=AsyncMock())
        self.expired = AsyncMock()
        self.now = 0
        self.delays = []
        async def sleep(delay):
            self.delays.append(delay)
            self.now += delay
            if len(self.delays) >= iterations:
                raise asyncio.CancelledError
        self.lock = asyncio.Lock()
        self.runner = session.SessionMaintenance(self.client, self.lock, self.expired,
                                                 clock=lambda: self.now, sleep=sleep)

    async def test_check_every_20_seconds_refresh_every_60(self):
        self.setup_runner(4)
        with self.assertRaises(asyncio.CancelledError):
            await self.runner.run()
        self.assertEqual(self.delays, [20, 20, 20, 20])
        self.assertEqual(self.client.refresh_authorization.await_count, 2)
        self.assertEqual(self.client.verify.await_count, 4)
        self.expired.assert_not_awaited()

    async def test_transient_error_retries_without_reauthentication(self):
        self.setup_runner(2)
        self.client.refresh_authorization.side_effect = [session.NordnetError('Temporary failure'), None]
        with self.assertRaises(asyncio.CancelledError):
            await self.runner.run()
        self.assertEqual(self.client.refresh_authorization.await_count, 2)
        self.client.verify.assert_awaited_once()
        self.expired.assert_not_awaited()

    async def test_rejected_refresh_reports_expiry_once_and_stops(self):
        self.setup_runner(2)
        self.client.refresh_authorization.side_effect = session.LoginExpired('Approval required')
        await self.runner.run()
        self.expired.assert_awaited_once()
        self.client.refresh_authorization.assert_awaited_once()
        self.client.verify.assert_not_awaited()
        self.assertEqual(self.delays, [])

    async def test_rejected_verification_reports_expiry_and_stops(self):
        self.setup_runner(2)
        self.client.verify.side_effect = session.LoginExpired('Approval required')
        await self.runner.run()
        self.expired.assert_awaited_once()
        self.assertEqual(self.delays, [])

    async def test_shared_lock_prevents_overlapping_session_requests(self):
        self.setup_runner(1)
        await self.lock.acquire()
        task = asyncio.create_task(self.runner.run())
        try:
            await asyncio.sleep(0)
            self.client.refresh_authorization.assert_not_awaited()
        finally:
            self.lock.release()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.client.refresh_authorization.assert_awaited_once()
