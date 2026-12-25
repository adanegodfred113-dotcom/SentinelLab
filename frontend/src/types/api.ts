export type DataSource = 'SIMULATED' | 'LIVE' | 'TEST';
export type Severity = 'INFO' | 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
export type AlertStatus = 'OPEN' | 'ACKNOWLEDGED' | 'RESOLVED';

export type NavRoute =
  | 'overview'
  | 'network'
  | 'discovery'
  | 'simulation'
  | 'security'
  | 'threats'
  | 'events'
  | 'analytics'
  | 'reports'
  | 'settings'
  | 'about';

export interface AuthStatus {
  authenticated: boolean;
  is_local_client: boolean;
  remote_auth_required: boolean;
  client_ip: string;
  local_ip: string | null;
}

export interface SystemMetrics {
  cpu_percent: number | null;
  memory_percent: number | null;
  memory_used_gb: number | null;
  memory_total_gb: number | null;
  disk_percent: number | null;
  disk_free_gb: number | null;
  bytes_sent: number | null;
  bytes_recv: number | null;
  source: DataSource;
  timestamp: string;
}

export interface SecurityEvent {
  id: string;
  event_code: string;
  timestamp: string;
  category: string;
  severity: Severity;
  source: DataSource;
  title: string;
  description: string;
  evidence: Record<string, unknown>;
  uncertainty_note: string;
  detection_rule_code: string | null;
  device_id: string | null;
  recommended_action: string;
  status: AlertStatus;
  acknowledged_at: string | null;
  resolved_at: string | null;
}

export interface DashboardSummary {
  app_name: string;
  app_version: string;
  network: {
    connected: boolean;
    local_ip: string | null;
    gateway: string | null;
    dns_servers: string[];
    latency_ms: number | null;
    latency_target: string | null;
    scanner_status: string;
    source: DataSource;
  };
  monitoring: {
    status: string;
    ws_clients: number;
    simulation_status: string;
    simulation_ticks: number;
  };
  counts: {
    discovered_devices: number;
    simulated_devices: number;
    active_simulated_devices: number;
    alert_simulated_devices: number;
    total_security_events: number;
    open_security_events: number;
    critical_high_open: number;
    live_events: number;
    simulated_events: number;
  };
  system: SystemMetrics;
  device_status_distribution: { status: string; count: number }[];
  severity_distribution: { severity: string; count: number }[];
  event_trends: { hour: string; LIVE: number; SIMULATED: number; TEST: number }[];
  recent_events: SecurityEvent[];
  latest_session: {
    name: string;
    mode: string;
    status: string;
    events_generated: number;
    alerts_triggered: number;
  } | null;
}

export interface DeviceRecord {
  id: string;
  name: string;
  device_type: string;
  source: DataSource;
  is_virtual: boolean;
  status: string;
  ip_address: string | null;
  mac_address: string | null;
  hostname: string | null;
  vendor: string | null;
  config: Record<string, any>;
  first_seen: string | null;
  last_seen: string | null;
}

export interface NetworkInterfaceInfo {
  name: string;
  ip_address: string | null;
  netmask: string | null;
  mac_address: string | null;
  is_up: boolean;
  speed_mbps: number | null;
  mtu: number | null;
  gateway: string | null;
  dns_servers: string[];
  suggested_subnet: string | null;
  source: DataSource;
}

export interface NetworkInfoResponse {
  connected: boolean;
  local_ip: string | null;
  gateway: string | null;
  dns_servers: string[];
  suggested_subnet: string | null;
  interfaces: NetworkInterfaceInfo[];
  system: SystemMetrics;
  source: DataSource;
}

export interface ActiveConnection {
  protocol: string;
  local_addr: string | null;
  local_port: number | null;
  remote_addr: string | null;
  remote_port: number | null;
  status: string;
  pid: number | null;
  process: string | null;
}

export interface DiagnosticItem {
  id?: number;
  check_type: string;
  target: string | null;
  success: boolean;
  latency_ms: number | null;
  packet_loss_pct?: number | null;
  resolved_ips?: string[];
  error?: string | null;
  source: DataSource;
  executed_at: string;
}

export interface DetectionRule {
  id: string;
  code: string;
  name: string;
  category: string;
  description: string;
  enabled: boolean;
  severity: Severity;
  threshold_value: number;
  window_seconds: number;
  recommended_action: string;
  updated_at: string | null;
}

export interface ScenarioItem {
  id: string;
  code: string;
  name: string;
  category: string;
  severity: Severity;
  description: string;
  steps: string[];
  defensive_recommendations: string[];
  source: DataSource;
  latest_session: {
    id: string;
    status: string;
    events_generated: number;
    alerts_triggered: number;
    started_at: string | null;
    stopped_at: string | null;
    summary: Record<string, any>;
  } | null;
}

export interface ReportRecord {
  id: string;
  title: string;
  format: 'PDF' | 'CSV' | 'JSON';
  period_hours: number;
  size_bytes: number;
  summary: Record<string, any>;
  created_at: string;
  file_exists: boolean;
}

export interface SettingItem {
  key: string;
  value: any;
  category: string;
  description: string;
  updated_at: string | null;
}
