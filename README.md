# SentinelLab

**Intelligent Cybersecurity, Network Monitoring & Virtual Electronics Simulation Platform**  
Version `1.0.0`

SentinelLab is a lightweight, locally hosted engineering platform designed for Windows workstations (optimized for 8 GB RAM / dual-core laptops). It unifies three disciplines inside a single responsive dark-first operations console:

1. **Authorized Live Network Monitoring & Diagnostics** (`LIVE`)
2. **Virtual Electronics & IoT Lab Simulation** (`SIMULATED`)
3. **Rule-Based Defensive Security Detection & Safe Training Scenarios** (`SIMULATED` / `LIVE` / `TEST`)

Every event, alert, reading, and chart strictly declares its data origin (`LIVE`, `SIMULATED`, or `TEST`). Unmeasurable OS metrics render honestly as `N/A` rather than fabricated numbers.

## Key Features

- **Overview Dashboard** — Live OS CPU/RAM/network counters, measured latency, discovered host count, active virtual IoT nodes, source-separated 12h event trend chart, device status distribution, and recent alerts.
- **Network Monitor** — Local IPv4, default gateway, DNS servers, active interface table, active TCP/UDP sockets via `psutil` (with graceful permission degradation), Ping, DNS Lookup, and Gateway reachability tests persisted to SQLite.
- **Authorized Device Discovery** — Conservative RFC1918 private subnet discovery with explicit authorization confirmation, rate limiting, progress tracking, cancellation, and public-IP blocking.
- **Virtual Electronics & IoT Lab** — 7 virtual device types (Temperature Sensor, Humidity Sensor, Motion Detector, Light Sensor, Virtual Relay with auto-interlock, Smart Switch, Virtual IoT Gateway) powered by a real backend state machine. Supports Start / Pause / Stop / Step Tick, Add / Remove devices, manual value overrides, and controlled anomaly injection.
- **Security Center & Scenario Lab** — 9 configurable rule-based detection rules plus 6 safe, isolated training scenarios (Port Scanning Behaviour, Repeated Failed Logins, Connection Bursts, Synthetic DoS Pattern, Compromised IoT Behaviour, Abnormal Sensor Readings).
- **Threat Analysis** — Category/source breakdown, top triggered rules, and high/critical priority queue with explicit uncertainty notes and recommended defensive actions.
- **Event Logs & Alert Management** — Searchable/filterable event table with evidence inspection modal and Acknowledge / Resolve lifecycle actions.
- **Analytics** — Historical severity, source, measured latency, and virtual lab environmental charts.
- **Reports** — Real downloadable **PDF** (ReportLab), **CSV**, and **JSON** reports generated from persisted SQLite data.
- **Settings & Backup** — Persisted theme, monitoring, simulation, retention, remote LAN access controls, pairing passcode rotation, and WAL-safe SQLite online backups.
- **Mobile Phone Access** — Responsive layout with mobile navigation drawer and HMAC-SHA256 pairing-passcode authentication for non-loopback LAN clients.

## Quick Start (Windows)

1. Double-click **`start_sentinellab.bat`** in the project root.
2. It launches the FastAPI backend (`http://127.0.0.1:8000`) and Vite frontend (`http://0.0.0.0:5173`), then opens `http://localhost:5173` in your browser.
3. Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`.

### Connecting Your Phone on the Same Wi-Fi

1. Make sure your laptop and phone are connected to the same local Wi-Fi network.
2. On the laptop, open **Settings → Mobile Phone LAN Access**.
3. Open the shown URL (e.g., `http://10.57.142.252:5173`) in your phone's browser.
4. Enter the auto-generated **Pairing Passcode** displayed exclusively on the laptop Settings page.
5. Never expose ports `5173` or `8000` directly to the public internet.

## Technology Stack

- **Backend:** Python 3.14, FastAPI, Uvicorn, SQLAlchemy 2, SQLite (WAL mode), Pydantic v2, psutil, WebSockets, ReportLab
- **Frontend:** React 18, TypeScript, Vite 6, Tailwind CSS 3, Lucide Icons, Recharts
- **Testing:** Pytest, HTTPX/TestClient, TypeScript strict checking (`tsc`), Vite production build

## Project Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — System design, modules, database schema, data flow
- [SECURITY.md](SECURITY.md) — Security model, LAN authentication, subnet guardrails, limitations
- [TESTING.md](TESTING.md) — Automated test suite, verification results, and environment notes


##Author:
  Adane Godfred Amofah 
  BSc. Computer Engineering 
  Ghana Communication Technology University 
