# Nordnet for Home Assistant

Custom Home Assistant integration for Nordnet portfolio values, using QR login
approved in the Nordnet mobile app. Requires **Home Assistant 2026.12 or newer**.
The website endpoints used by this integration are unofficial and may change.

## Setup

1. Copy `custom_components/nordnet` into your Home Assistant `custom_components` directory.
2. Restart Home Assistant and add **Nordnet portfolio** under Settings → Devices & services.
3. Choose the country used by your Nordnet app. Reauthentication opens the QR screen directly.
4. Scan the QR code, approve on your phone, and submit the form. If approval is
   still pending, wait a few seconds and submit again.
5. Choose the accounts to include.

Supported countries: Denmark, Sweden, Norway, and Finland. QR authentication and
account reads have been exercised against a live account; the full Home Assistant
pairing flow and long-running session behavior still need live validation.

## Sensors

The integration creates one portfolio sensor per currency. Accounts in different
currencies are never combined. Each sensor exposes:

- Total own capital, including investments and cash.
- Daily change and percentage, when the required source data is available.
- Number of included accounts and the last successful update time.

Values refresh every five minutes. Use the sensors in any standard Home Assistant
card or automation. No dashboard layout or installation-specific configuration
is included.

While loaded, the integration checks the approved web session every 20 seconds
and sends its normal authorization renewal request every 60 seconds. Session
maintenance does not fetch the portfolio more frequently. Rejected sessions
still require QR approval; temporary network errors are retried.
The renewal behavior follows the unofficial web client and still needs
long-duration live validation.

Daily change is `own_capital - own_capital_morning - net deposits today`.
The percentage divides that amount by positive morning own capital. This is a
simple cash-adjusted change, not a time-weighted investment return; Nordnet's
own return figures can differ. Missing daily inputs remain unknown.

## Authentication and compatibility

Passwords and session tokens are not saved. Restarting Home Assistant or an
expired Nordnet session requires a new QR approval. Selected account identifiers
are stored in Home Assistant configuration. No official MCP beta invitation is
needed. See [SECURITY.md](SECURITY.md) for credential and data handling.

This version replaces the old password setup and per-holding sensors with QR
pairing and portfolio totals. Existing installations must pair again and update
cards or automations that used the old holding entities.

## Development

```sh
python3 -m pip install -r tests/requirements.txt
python3 -m unittest discover -s tests -v
```

The framework-level pairing and shared-connection tests additionally require
`tests/requirements-ha.txt` and Python 3.14.2 or newer. CI runs both test sets.

Tests cover login approval, nonce rotation, expiry, cookie cleanup, request
handling, portfolio calculations, and currency separation. They do not replace
live Home Assistant integration testing.

QR protocol reference and attribution: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
