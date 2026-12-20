"""Run from the repository root; no Home Assistant installation required."""
import argparse
import asyncio
import importlib.util
from pathlib import Path
import sys

import aiohttp
import qrcode

module_path = Path(__file__).resolve().parents[1] / "custom_components/nordnet/qr_client.py"
spec = importlib.util.spec_from_file_location("nordnet_qr", module_path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


async def probe(market, start_only):
    # Dedicated cookie jar, disposed with this process; never HA's shared jar.
    async with aiohttp.ClientSession() as http:
        client = module.QRClient(http, market)
        try:
            url = await client.start()
            if start_only:
                print("Nordnet QR start endpoint reachable; login order created. No account login attempted.")
                return
            print(f"Scan with your Nordnet {market.upper()} app and approve on your phone. Code expires in 100 seconds.", flush=True)
            displayed = None
            while True:
                if client.qr_url != displayed:
                    qr = qrcode.QRCode(border=4)
                    qr.add_data(client.qr_url)
                    qr.make(fit=True)
                    qr.print_ascii(invert=True)
                    displayed = client.qr_url
                await asyncio.sleep(2)
                state = await client.poll()
                if state == "signed":
                    break
                if state == "captured":
                    print("Code scanned; waiting for your approval.", flush=True)
            accounts = await client.accounts()
            # Validate access without printing names, balances, account IDs or tokens.
            if not isinstance(accounts, list):
                raise module.NordnetError("Unexpected account response")
            checked = 0
            for account in accounts:
                account_id = account.get("accid", account.get("account_id"))
                if account_id is None:
                    continue
                await client.account_info(account_id)
                await client.positions(account_id)
                checked += 1
            if not checked:
                raise module.NordnetError("Login succeeded but no readable account IDs were found")
            print(f"SUCCESS: authenticated; balances and positions readable for {checked} account(s). No financial data or token written to disk.")
        finally:
            client.clear()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--market", choices=("dk", "se", "no", "fi"), default="dk")
    parser.add_argument("--start-only", action="store_true", help="Test the public QR start endpoint without scanning")
    args = parser.parse_args()
    try:
        asyncio.run(probe(args.market, args.start_only))
    except module.NordnetError as exc:
        sys.exit(str(exc))
    except KeyboardInterrupt:
        sys.exit("Login cancelled.")
