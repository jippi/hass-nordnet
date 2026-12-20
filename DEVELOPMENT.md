# Development status

Branch: `feature/qr-login`; version: `0.4.0`.

## Verified

- QR start endpoint from Mac and Raspberry Pi.
- User-approved QR login from the Pi; balances and positions readable.
  The probe discarded the session on exit.
- Unit tests cover nonce rotation, expiry, verification, cash-flow calculations,
  currency separation, missing data, and dashboard/resource preservation.
- Dashboard card preview uses clearly labeled example data only.

## Pending live validation

- Run the prepared installer; it checks integration imports and Home Assistant
  selectors using the installed container's actual Python environment before restart.
- Pair inside Home Assistant, choose accounts, and verify portfolio values.
- Check normal session lifetime during five-minute refreshes. Login must be
  approved again after restart/expiry; no token persistence or expiry bypass.

## Standalone probe

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r tools/requirements.txt
.venv/bin/python tools/probe_qr.py --market dk
```

Scan the terminal QR with your Nordnet app. Successful output contains only a
status and account count, with no balances, account numbers or tokens. The
session is discarded when the probe exits. Do not commit QR codes, cookies,
session tokens or real account responses.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

For import/schema checks inside Home Assistant's Python environment, run
`tools/smoke_ha.py`. This script makes no network or account requests.
