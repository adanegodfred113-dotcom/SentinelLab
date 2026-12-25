# SentinelLab Security Model

## Core Principles

1. **Defensive & Educational Only** — SentinelLab provides no offensive exploit payloads, credential-theft logic, authentication bypasses, or public-network scanning capabilities.
2. **Strict Source Separation** — Every record and UI badge distinguishes `LIVE` OS/network measurements from `SIMULATED` virtual electronics data and `TEST` records.
3. **No Fabricated Readings** — If a metric cannot be read (e.g., unreachable gateway or OS permission denial), the API returns `null` and the UI displays `N/A`.

## Network Discovery Guardrails

- Only private IPv4 RFC1918 / link-local / loopback ranges (`prefixlen >= 24`) are permitted by `validate_authorized_private_subnet`.
- Public IP ranges and broad networks (e.g., `/16`) are rejected with HTTP `400`.
- Users must explicitly check an authorization confirmation box before initiating a scan.
- Scans use conservative per-host rate limits (`scan_rate_limit_ms`, default `25 ms`) and support immediate cancellation.
- Targets for `ping` and `dns` checks are strictly validated against shell metacharacters and executed without `shell=True`.

## Remote LAN Authentication

- FastAPI binds to `127.0.0.1:8000` by default; the Vite dev server proxies `/api` and `/ws` with `X-Forwarded-For` preserved.
- Local loopback clients (`127.0.0.1`, `::1`) operate directly as the laptop administrator.
- Non-loopback LAN clients (e.g., a phone connected over Wi-Fi) must authenticate with the auto-generated pairing passcode stored PBKDF2-SHA256 hashed (120,000 iterations) in SQLite.
- Pairing passcode display and rotation (`/api/auth/pairing-info`, `/api/auth/rotate-passcode`) and local database backups (`/api/settings/backup`) are strictly restricted to loopback clients (`403 Forbidden` for remote LAN clients).
- Authenticated remote clients receive an HMAC-SHA256 signed bearer token valid for 12 hours.
- **No hardcoded secrets** exist anywhere in source code.

## Known Limitations

- On Windows, inspecting owning process names for certain system-level TCP/UDP sockets via `psutil.net_connections()` may require elevated Administrator privileges; SentinelLab degrades gracefully and reports `permission_limited: true`.
- ARP-based MAC address resolution only returns MAC addresses for hosts on the same Layer-2 broadcast domain.
- Windows Firewall may prompt once to allow Node.js (Vite port `5173`) on Private networks so a phone on Wi-Fi can connect. Do not allow it on Public networks.
- The backend is intended for trusted local home/lab networks, not direct public internet exposure (no TLS termination built in).
