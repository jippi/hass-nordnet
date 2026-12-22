import importlib.util
import aiohttp
from pathlib import Path
import unittest
from unittest.mock import AsyncMock
from yarl import URL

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

    async def test_clear_removes_session_cookies_and_pending_order(self):
        async with aiohttp.ClientSession() as http:
            client = qr.QRClient(http)
            http.cookie_jar.update_cookies({'NNX_SESSION_ID': 'test-only'}, URL('https://www.nordnet.dk/'))
            client._token = 'test-only'
            client._order = {'signing': 'example', 'login': 'example'}
            client.clear()
            self.assertEqual(len(http.cookie_jar), 0)
            self.assertIsNone(client._token)
            self.assertIsNone(client.qr_url)

    async def test_start_does_not_reuse_previous_session_cookies(self):
        async with aiohttp.ClientSession() as http:
            client = qr.QRClient(http)
            http.cookie_jar.update_cookies({'NNX_SESSION_ID': 'test-only'}, URL('https://www.nordnet.dk/'))
            client._request = AsyncMock(return_value=({'signingNonce': 'example-s', 'loginNonce': 'example-l'}, {}))
            await client.start()
            self.assertEqual(len(http.cookie_jar), 0)

    async def test_requests_disable_redirects_and_do_not_disclose_error_body(self):
        class FakeResponse:
            status = 401
            cookies = {}
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                pass
        from unittest.mock import Mock
        http = Mock()
        http.request.return_value = FakeResponse()
        client = qr.QRClient(http)
        client._token = 'test-only'
        with self.assertRaises(qr.LoginExpired) as caught:
            await client._request('GET', 'https://public.nordnet.dk/api/2/accounts')
        self.assertNotIn('test-only', str(caught.exception))
        self.assertFalse(http.request.call_args.kwargs['allow_redirects'])
        http.cookie_jar.clear.assert_called_once()
        self.assertIsNone(client._token)

    async def test_authorization_refresh_uses_existing_approved_session(self):
        client = self.make_client()
        client._token = 'test-only'
        client._request.return_value = ('', {})
        await client.refresh_authorization()
        call = client._request.call_args
        self.assertEqual(call.args, ('POST', 'https://www.nordnet.dk/nnxapi/authorization/v1/tokens'))
        self.assertEqual(call.kwargs['headers']['Cookie'], 'NNX_SESSION_ID=test-only')
        self.assertEqual(call.kwargs['json'], {})

    async def test_malformed_verification_does_not_discard_trusted_session(self):
        client = self.make_client()
        client._token = 'test-only'
        client._request.return_value = ({}, {})
        with self.assertRaises(qr.NordnetError):
            await client.verify()
        self.assertEqual(client._token, 'test-only')

    async def test_live_session_adopts_rotated_web_cookie(self):
        from http.cookies import SimpleCookie
        from unittest.mock import Mock
        class FakeResponse:
            status = 200
            cookies = SimpleCookie({'NNX_SESSION_ID': 'replacement-test-only'})
            async def __aenter__(self): return self
            async def __aexit__(self, *args): pass
            async def text(self): return ''
        http = Mock()
        http.request.return_value = FakeResponse()
        client = qr.QRClient(http)
        client._token = 'previous-test-only'
        await client._request('POST', client.web + '/nnxapi/authorization/v1/tokens', text=True)
        self.assertEqual(client._headers()['Cookie'], 'NNX_SESSION_ID=replacement-test-only')

    def test_only_supported_markets(self):
        with self.assertRaises(ValueError):
            qr.QRClient(None, "evil.example")


if __name__ == "__main__":
    unittest.main()
