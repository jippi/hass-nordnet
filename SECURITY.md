# Security

This is an experimental, unofficial integration. It implements Nordnet login and
account reads, but its normal web session is **not a server-enforced read-only
credential** and may carry broader permissions. No trading methods are implemented.

Login requires approval in the Nordnet mobile app. TLS validation stays enabled,
and authenticated requests do not follow redirects. Session tokens and login
nonces are held in memory; discarding the client clears its dedicated cookie jar.
This does not guarantee secure erasure from memory, swap, or crash dumps.

Selected account identifiers are saved in Home Assistant configuration. Portfolio
values are exposed as sensors and may be retained by the recorder and backups.
Protect access to the Home Assistant installation, its sensors, and its backups.

Report vulnerabilities through GitHub private vulnerability reporting if available.
Otherwise ask for a private reporting channel without posting sensitive details.
Never attach tokens, cookies, QR codes, account numbers, or unredacted account/HA
exports to public issues.
