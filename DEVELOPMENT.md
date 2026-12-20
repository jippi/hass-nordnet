# QR login development

Branch `feature/qr-login` is experimental. The existing Home Assistant config
flow is still the upstream password flow. Do not install this branch as a
working QR integration yet.

## First milestone: approve a login and verify portfolio reads

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r tools/requirements.txt
.venv/bin/python tools/probe_qr.py --market dk
```

Scan the terminal QR with your Nordnet app and approve on your phone. A successful
probe prints only a success message and account count, without financial data.
The probe closes afterward and its session is discarded. It does not keep a
background login alive, place orders, or write a session token to disk.

The client uses Nordnet's normal QR approval flow and unofficial website
endpoints, following the reference implementation linked in THIRD_PARTY_NOTICES.
No Nordnet MCP beta invitation or external API key is required by this flow.
**This is not yet verified with the owner's Danish account.** An endpoint
smoke check or mocked test does not prove a full login works.

The code only implements authentication and portfolio reads, but the normal
Nordnet web session can carry broader permissions. It is not a scoped read-only
API credential. Never publish session tokens, cookies, QR screenshots or nonces.
The HTTP session must have a dedicated cookie jar, never Home Assistant's shared
session. Let Nordnet enforce session expiry; request a new user-approved login
when required. No expiry bypass is implemented.

## Next milestone after a successful probe

Replace the password config flow with local QR pairing and reauthentication;
modernize Home Assistant setup/unload and coordinator lifecycle; add portfolio
value sensors using verified response fields. Then add a compact card below
Huskeliste. Daily change must come from verified account performance data;
do not label lifetime return or a deposit-influenced balance difference as today's gain.

## Tests

```sh
python3 -m unittest discover -s tests -v
```
