# SentinelLab Testing & Verification

## Automated Backend Tests

Run from `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Test suite (`backend/tests/test_sentinellab.py`) covers 11 integration test groups using an isolated temporary SQLite database:

1. `test_health_and_about` — Health endpoint & runtime metadata
2. `test_dashboard_summary_uses_real_data` — Live OS metrics, source tagging, 12h trend buckets
3. `test_virtual_device_crud_and_persistence` — Add, read, update, delete virtual IoT devices
4. `test_simulation_lifecycle_and_anomaly_detection` — Start, pause, step, anomaly injection, automatic Cooling Fan Relay interlock, clear override, stop
5. `test_security_scenarios_and_alert_lifecycle` — All 6 training scenarios, alert filtering, Acknowledge/Resolve lifecycle, scenario reset
6. `test_subnet_safety_guards` — Blocks public IPs, blocks `/16`, requires explicit authorization flag
7. `test_network_info_and_connections` — Live interface & socket inspection
8. `test_report_generation_pdf_csv_json` — Real PDF (`%PDF` header verified), CSV, and JSON generation, download, and deletion
9. `test_settings_persistence_and_backup` — Settings persistence in SQLite & WAL-safe online backup creation
10. `test_lan_auth_enforced_for_remote_clients` — Blocks unauthenticated remote requests (`401`), blocks remote pairing-info (`403`), rejects wrong PIN (`401`), validates issued bearer token (`200`)
11. `test_analytics_and_security_rules` — Analytics aggregation & detection rule threshold persistence

## Frontend Verification

Run from `frontend/`:

```powershell
npm.cmd run build
```

This executes strict TypeScript type-checking (`tsc`) followed by a full Vite production bundle.

## Unverified / Environment-Dependent Items

- Real mobile phone Wi-Fi connection depends on Windows Firewall permitting Private-network access to port `5173` on the local Wi-Fi subnet (`10.57.142.252`).
- Physical hardware sensors (ESP32/Arduino) are intentionally not required; all IoT hardware is simulated in the backend engine.
- Some Windows system socket PIDs may show `N/A` without elevated privileges.
