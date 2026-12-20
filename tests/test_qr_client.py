import importlib.util
from pathlib import Path
import unittest
from unittest.mock import AsyncMock

path = Path(__file__).resolve().parents[1] / "custom_components/nordnet/qr_client.py"
spec = importlib.util.spec_from_file_location("nordnet_qr", path)
qr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qr)


class QRTests(unittest.IsolatedAsyncioTestCase):
    def make_client(self):
        client = qr.QRClient(None, "dk", clock=lambda: 0)
        client._request = AsyncMock()
        return client

    async def test_latest_nonces_used_after_scan(self):
        client = self.make_client()
        client._request.side_effect = [
            ({"signingNonce": "original-sign", "loginNonce": "original-login"}, {}),
            ({"state": "CAPTURED", "signingNonce": "new-sign", "loginNonce": "new-login"}, {}),
            ({"state": "SIGNED"}, {}),
            ("", {}), ("", {"NNX_SESSION_ID": "secret-token"}),
            ("", {}), ('', {}), ({"hasOnpremSession": True}, {}),
        ]
        self.assertIn("www.nordnet.dk/login/web/app", await client.start())
        self.assertEqual(await client.poll(), "captured")
        self.assertEqual(await client.poll(), "signed")
        calls = client._request.call_args_list
        self.assertEqual(calls[2].kwargs["json"], {"signingNonce": "new-sign"})
        self.assertEqual(calls[4].kwargs["json"]["luna"], {"signingNonce": "new-sign", "loginNonce": "new-login"})
        self.assertIsNone(client.qr_url)
        self.assertEqual(client._token, "secret-token")

    async def test_expired_code_does_not_poll(self):
        client = self.make_client()
        client._order = {"started": -101}
        with self.assertRaises(qr.LoginExpired):
            await client.poll()
        client._request.assert_not_called()
        self.assertIsNone(client._order)

    async def test_failed_verification_never_accepts_token(self):
        client = self.make_client()
        client._order = {"signing": "s", "login": "l", "started": 0}
        client._request.side_effect = [
            ({"state": "SIGNED"}, {}), ("", {}),
            ("", {"NNX_SESSION_ID": "not-verified"}), ("", {}),
            ("", {}), ({"hasOnpremSession": False}, {}),
        ]
        with self.assertRaises(qr.LoginExpired):
            await client.poll()
        self.assertIsNone(client._token)
        self.assertIsNone(client._order)

    async def test_scan_extends_deadline_only_once(self):
        client = self.make_client()
        client._order = {"signing": "s", "login": "l", "started": 0, "captured": False}
        client._request.return_value = ({"state": "CAPTURED"}, {})
        client._clock = lambda: 90
        await client.poll()
        client._clock = lambda: 180
        await client.poll()
        client._clock = lambda: 191
        with self.assertRaises(qr.LoginExpired):
            await client.poll()
        self.assertEqual(client._request.await_count, 2)

    async def test_portfolio_requests_are_get_and_no_cookie_forwarded(self):
        client = self.make_client()
        client._token = "secret"
        client._request.return_value = ([], {})
        await client.accounts()
        await client.account_info(1)
        await client.positions(1)
        for call in client._request.call_args_list:
            self.assertEqual(call.args[0], "GET")
            self.assertTrue(call.args[1].startswith("https://public.nordnet.dk/api/2/accounts"))
            self.assertNotIn("Cookie", call.kwargs["headers"])
            self.assertIn("Authorization", call.kwargs["headers"])

    async def test_auth_failure_discards_session(self):
        client = self.make_client()
        client._token = "expired"
        client._request.side_effect = qr.LoginExpired("new login required")
        with self.assertRaises(qr.LoginExpired):
            await client.accounts()
        self.assertIsNone(client._token)

    async def test_verification_false_discards_session(self):
        client = self.make_client()
        client._token = "expired"
        client._request.return_value = ({"hasOnpremSession": False}, {})
        with self.assertRaises(qr.LoginExpired):
            await client.verify()
        self.assertIsNone(client._token)

    async def test_http_204_transactions_means_no_cash_flow(self):
        client = self.make_client()
        client._token = "active"
        client._request.return_value = (None, {})
        self.assertEqual(await client.transactions_today(1), [])

    def test_only_supported_markets(self):
        with self.assertRaises(ValueError):
            qr.QRClient(None, "evil.example")


if __name__ == "__main__":
    unittest.main()
