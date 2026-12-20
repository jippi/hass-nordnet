# Nordnet portfolio for Home Assistant

Development fork of [jippi/hass-nordnet](https://github.com/jippi/hass-nordnet),
replacing obsolete password login with QR approval in the Nordnet mobile app.
Targets Home Assistant **2026.12 or newer**. The QR login prototype has been
verified from a Raspberry Pi with successful account and position reads.
The Home Assistant pairing flow and dashboard integration are newly implemented;
installation and full Home Assistant pairing still need live validation.

## Features

- QR pairing in Settings → Devices & services → Add integration → Nordnet portfolio.
- Account selection and combined portfolio value, with separate totals per currency.
- Daily change adjusted for net deposits/withdrawals, using morning own capital.
- Compact Danish dashboard card with value, daily amount/percentage, and update time.
- Five-minute portfolio refresh. Expired sessions prompt Home Assistant reauthentication.

The client implements account reads and login requests only, with no trading
methods. Its underlying Nordnet web session is **not a scoped read-only API
credential**. Tokens and passwords are never saved; selected account numbers
are stored privately in Home Assistant configuration. Restarting Home Assistant
requires a new QR approval. There is no dependency on Nordnet's official MCP beta.
Website endpoints are unofficial and may change.

See [SECURITY.md](SECURITY.md) for the publication review, privacy boundaries,
and the limits of the integration's read-only behavior.

**HACS listing is blocked by unresolved upstream licensing.** See
[LICENSE_STATUS.md](LICENSE_STATUS.md). No blanket license has been assigned
to the upstream code in this fork.

## Install manually

1. Copy `custom_components/nordnet` to `/config/custom_components/nordnet`.
2. Restart Home Assistant and add **Nordnet portfolio** under Devices & services.
3. Choose your country, scan and approve with the Nordnet app, then submit and
   choose accounts. If approval is still pending, wait a few seconds and submit again.
4. Copy `dashboard/nordnet-card.js` to `/config/www/nordnet-card.js` and add a
   JavaScript module resource `/local/nordnet-card.js?v=0.4.0`.
5. Add this card at the desired dashboard location:

```yaml
type: custom:nordnet-portfolio-card
```

The card automatically finds this integration's portfolio sensors. An optional
`entity` setting restricts it to one sensor.

## Project Raspberry Pi installer

`sudo python3 tools/install_pi.py` is specifically for the owner's existing
Docker setup at `/opt/homeassistant`. It validates imports and configuration,
backs up affected files, adds the card immediately after **Huskeliste**, and
briefly restarts the `homeassistant` container. It preserves other dashboard
cards and resources. Do not use this script on a different deployment.

## Daily change

Nordnet documents `account_sum` as cash ledgers, not total portfolio value.
This integration uses `own_capital`. Daily change is:

```
own_capital - own_capital_morning - net deposits today
```

The displayed percentage divides that change by positive morning own capital.
It is a simple cash-adjusted daily change, not a time-weighted return. Nordnet's
own return figures can differ. Missing daily inputs produce an unknown daily
change instead of an invented zero. Different currencies are never added together.
Source: [Nordnet account and transaction schemas](https://www.nordnet.dk/externalapi/docs/api).

See [DEVELOPMENT.md](DEVELOPMENT.md) for the standalone QR probe and validation.
QR protocol reference and attribution: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
