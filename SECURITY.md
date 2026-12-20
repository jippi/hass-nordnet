# Security and publication status

This is an experimental, unofficial integration, not a security-certified
banking client. Publishing source code does not publish a user's account
connection. No Nordnet session, password, account export, or Home Assistant
configuration is required in this repository.

## Runtime boundaries

- The implemented Nordnet operations are login and account reads. The underlying
  web session is **not a server-enforced read-only credential** and may carry
  broader permissions. There are no trading methods in this integration.
- Login requires the user's approval in the Nordnet app. TLS validation stays
  enabled, and authenticated HTTP requests do not follow redirects.
- Tokens and pending login nonces are held in memory. Clearing the client also
  clears its dedicated cookie jar. This is not a guarantee of secure erasure
  from process memory, swap, or crash dumps.
- Selected account identifiers are saved in Home Assistant configuration.
  Portfolio values are exposed as Home Assistant sensors and can be recorded
  in its database and backups. Anyone allowed to view those sensors can see
  the values, including on a wall dashboard. Protect that HA installation and
  its backups accordingly.
- Home Assistant restart or Nordnet session expiry requires a new QR approval.
  No official MCP beta access or stored Nordnet password is used.
- The optional Pi installer runs as root and is specific to one Docker layout.
  Review and run only a trusted checkout; do not run it from an untrusted or
  shared writable directory. It uses `/usr/bin/docker` without a shell.

## Publication review, 2026-12-20

This review was performed during development by the coding assistant. It is not
an independent penetration test or a guarantee that no vulnerabilities exist.

- Gitleaks 8.30.1 reported no leaks in the files or the 38 Git commits it scanned
  across available refs. GitHub's secret-scanning API returned no alerts at
  review time. Secret scanners do not recognize every possible credential.
- `pip-audit` reported no known vulnerabilities in the probe's currently
  resolved dependencies, including aiohttp 3.14.5 and qrcode 8.2. This does not
  audit all packages in a user's Home Assistant installation. The probe's
  minimum aiohttp version was raised to the reviewed version.
- Bandit reported no medium/high findings. Seven low-severity subprocess import
  and invocation notices remain in the Pi installer. Those commands were
  manually checked: arguments are fixed/locally constructed, Docker has an
  absolute executable path, and no shell is used.
- The unit suite includes cookie cleanup, expiry/approval handling, disabled
  redirects, sanitized authentication errors, portfolio arithmetic, and
  preservation of existing dashboard cards/resources.
- CI actions use immutable revision pins, read-only repository permissions,
  and checkout without persisted Git credentials. Dependency update checks
  are configured. These measures do not make third-party dependencies risk-free.

Full Home Assistant pairing, a successful installer run, and long-duration
session behavior still require live validation. See [DEVELOPMENT.md](DEVELOPMENT.md).
HACS listing also has an unresolved upstream licensing requirement; see
[LICENSE_STATUS.md](LICENSE_STATUS.md). This is separate from the credential review.

## Reporting a problem

Use the repository's private vulnerability reporting feature if available.
Do not post tokens, cookies, QR codes, account numbers, HA storage, or portfolio
exports in public issues. If private reporting is unavailable, open an issue
asking for a private reporting channel without disclosing sensitive details.
