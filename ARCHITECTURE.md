# SentinelLab Architecture

```mermaid
flowchart LR
    UI["React + TS + Vite UI\n(Desktop & Mobile Browser)"] <-->|"REST /api/* & WebSocket /ws"| API["FastAPI Backend\n(Uvicorn 127.0.0.1:8000)"]
    API --> AUTH["LAN Auth Guard\n(Loopback vs Bearer Token)"]
    API --> SIM["Simulation Engine\n(Virtual IoT Physics & Interlocks)"]
    API --> NET["Network Monitor\n(psutil, socket, ping, arp)"]
    API --> DET["Detection Engine\n(9 Configurable Rules)"]
    API --> SCN["Scenario Runner\n(6 Isolated Training Scenarios)"]
    API --> REP["Report Generator\n(PDF / CSV / JSON)"]
    SIM --> DET
    NET --> DET
    SCN --> DET
    SIM --> DB[("SQLite (WAL Mode)\nsentinellab.db")]
    NET --> DB
    DET --> DB
    SCN --> DB
    REP --> DB
```

## Backend Structure (`backend/app/`)

| Module | Responsibility |
| --- | --- |
| `main.py` | FastAPI lifespan, CORS, WebSocket `/ws`, background OS telemetry broadcaster, router registration |
| `core/config.py` | Typed environment configuration via `pydantic-settings` |
| `core/database.py` | SQLite WAL engine, foreign keys, idempotent versioned migrations (`schema_migrations`), online backup helper |
| `core/auth.py` | PBKDF2-hashed random LAN pairing passcode, HMAC-SHA256 bearer tokens, loopback vs remote enforcement |
| `core/seed.py` | Idempotent seeding of 9 detection rules, 6 scenarios, default settings, and 7 starter virtual IoT devices |
| `core/ws_manager.py` | Async WebSocket connection pool & JSON broadcast |
| `models/entities.py` | Normalized ORM schema (`devices`, `network_interfaces`, `device_observations`, `detection_rules`, `security_events`, `simulation_scenarios`, `simulation_sessions`, `sensor_readings`, `diagnostic_results`, `app_settings`, `reports`) |
| `simulation/engine.py` | Virtual electronics physics loop (drift, noise, thermal cooling interlock, overrides, anomaly injection, retention pruning) |
| `network/monitor.py` | Real OS metrics, interfaces, sockets, ping/DNS/gateway tests, private-only cancellable subnet scanner |
| `security/detection.py` | Sliding-window rule engine with cooldowns, evidence JSON, uncertainty notes, and remediation guidance |
| `security/scenarios.py` | Safe isolated synthetic scenario executor |
| `reporting/generator.py` | Real PDF (ReportLab), CSV, and JSON report generation |
| `api/*.py` | Modular REST routers for `auth`, `dashboard`, `network`, `devices`, `security`, `events`, `simulation`, `scenarios`, `analytics`, `reports`, `settings` |

## Frontend Structure (`frontend/src/`)

- `App.tsx` — Persistent responsive shell (desktop sidebar + mobile navigation drawer + WebSocket listener + alert toast + theme switcher + remote LAN login gate)
- `lib/api.ts` — Typed REST fetch helper, auth token storage, WebSocket URL builder, authenticated report download
- `hooks/useWebSocket.ts` — Auto-reconnecting WebSocket client with keepalive ping
- `components/` — `BrandLogo`, `Badges` (`SourceBadge`, `SeverityBadge`, `StatusBadge`), `Modal` (native `<dialog>`), `StatCard`, `EmptyState`, `LanLoginScreen`
- `pages/` — 11 implemented views: `OverviewPage`, `NetworkMonitorPage`, `DeviceDiscoveryPage`, `VirtualLabPage`, `SecurityCenterPage`, `ThreatAnalysisPage`, `EventLogsPage`, `AnalyticsPage`, `ReportsPage`, `SettingsPage`, `AboutPage`

## Resource Efficiency

- SQLite WAL mode avoids external database servers (zero extra RAM footprint).
- Background telemetry broadcasts only when WebSocket clients are actively connected.
- Sensor reading retention pruning keeps disk usage bounded on storage-constrained laptops.
