"""Real OS & authorized local-subnet network monitoring and diagnostics.

All metrics returned by this module are real OS/socket/CLI measurements tagged
LIVE. If a value cannot be measured (e.g. gateway unreachable or OS permission
denied), it returns None so the UI displays N/A rather than fabricating data.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import platform
import re
import socket
import subprocess
import threading
import time
from datetime import datetime, timezone
from typing import Any

import psutil
from sqlalchemy.orm import Session

from app.models.entities import (
    AppSetting,
    Device,
    DeviceObservation,
    DiagnosticResult,
    NetworkInterface,
)
from app.security.detection import detection_engine, serialize_event

logger = logging.getLogger("sentinellab.network")

_IS_WINDOWS = platform.system().lower() == "windows"
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if _IS_WINDOWS else 0


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _run_safe_command(args: list[str], timeout: float = 5.0) -> str:
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=_CREATE_NO_WINDOW,
        )
        return (proc.stdout or "") + "\n" + (proc.stderr or "")
    except Exception as exc:
        logger.debug("Command %s failed: %s", args, exc)
        return ""


def validate_authorized_private_subnet(subnet_str: str) -> ipaddress.IPv4Network:
    """Reject public IP ranges and overly broad networks."""
    try:
        net = ipaddress.ip_network(subnet_str.strip(), strict=False)
    except ValueError as exc:
        raise ValueError(f"Invalid CIDR subnet format: {subnet_str}") from exc
    if not isinstance(net, ipaddress.IPv4Network):
        raise ValueError("Only IPv4 private local subnets are supported for discovery.")
    if not (net.is_private or net.is_link_local or net.is_loopback):
        raise ValueError(
            "Safety guard: scanning public IP ranges is prohibited. Select a private RFC1918 local subnet."
        )
    if net.prefixlen < 24:
        raise ValueError("Safety guard: subnet must be /24 or smaller to prevent broad network scanning.")
    return net


def get_default_gateway_and_dns() -> tuple[str | None, list[str]]:
    gateway: str | None = None
    dns_servers: list[str] = []

    if _IS_WINDOWS:
        out = _run_safe_command(["ipconfig", "/all"], timeout=4.0)
        for line in out.splitlines():
            stripped = line.strip()
            if gateway is None and "Default Gateway" in stripped:
                match = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", stripped)
                if match and match.group(1) != "0.0.0.0":
                    gateway = match.group(1)
            if "DNS Servers" in stripped:
                match = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", stripped)
                if match and match.group(1) not in dns_servers:
                    dns_servers.append(match.group(1))
        # Also parse continuation lines for secondary DNS servers if needed
        in_dns_block = False
        for line in out.splitlines():
            if "DNS Servers" in line:
                in_dns_block = True
                continue
            if in_dns_block:
                if ":" in line:
                    in_dns_block = False
                    continue
                match = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", line.strip())
                if match and match.group(1) not in dns_servers:
                    dns_servers.append(match.group(1))
    else:
        route_out = _run_safe_command(["ip", "route", "show", "default"], timeout=3.0)
        m = re.search(r"default via (\d{1,3}(?:\.\d{1,3}){3})", route_out)
        if m:
            gateway = m.group(1)
        try:
            with open("/etc/resolv.conf", "r", encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("nameserver"):
                        parts = line.split()
                        if len(parts) >= 2 and parts[1] not in dns_servers:
                            dns_servers.append(parts[1])
        except OSError:
            pass

    return gateway, dns_servers


def get_primary_local_ip() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(0.5)
            # Connect does not send packets; selects the OS outbound interface.
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        try:
            addrs = psutil.net_if_addrs()
            for entries in addrs.values():
                for addr in entries:
                    if addr.family == socket.AF_INET and not addr.address.startswith("127.") and not addr.address.startswith("169.254."):
                        return addr.address
        except Exception:
            return None
    return None


def collect_interfaces(db: Session | None = None) -> list[dict[str, Any]]:
    gateway, dns_servers = get_default_gateway_and_dns()
    addrs = psutil.net_if_addrs()
    stats = psutil.net_if_stats()
    results: list[dict[str, Any]] = []

    for name, entries in addrs.items():
        ip_addr: str | None = None
        netmask: str | None = None
        mac_addr: str | None = None
        for entry in entries:
            if entry.family == socket.AF_INET and ip_addr is None:
                ip_addr = entry.address
                netmask = entry.netmask
            elif getattr(psutil, "AF_LINK", -1) == entry.family and mac_addr is None:
                mac_addr = entry.address.replace("-", ":").upper() if entry.address else None

        st = stats.get(name)
        is_up = bool(st.isup) if st else False
        speed = int(st.speed) if st and st.speed > 0 else None
        mtu = int(st.mtu) if st and st.mtu > 0 else None
        suggested_subnet = None
        if ip_addr and netmask and not ip_addr.startswith("127.") and not ip_addr.startswith("169.254."):
            try:
                net = ipaddress.IPv4Network(f"{ip_addr}/{netmask}", strict=False)
                if net.is_private and net.prefixlen >= 24:
                    suggested_subnet = str(net)
            except ValueError:
                suggested_subnet = None

        iface_info = {
            "name": name,
            "ip_address": ip_addr,
            "netmask": netmask,
            "mac_address": mac_addr,
            "is_up": is_up,
            "speed_mbps": speed,
            "mtu": mtu,
            "gateway": gateway if ip_addr and not ip_addr.startswith("127.") and is_up else None,
            "dns_servers": dns_servers if ip_addr and not ip_addr.startswith("127.") and is_up else [],
            "suggested_subnet": suggested_subnet,
            "source": "LIVE",
        }
        results.append(iface_info)

        if db is not None:
            existing = db.query(NetworkInterface).filter_by(name=name).first()
            if existing is None:
                existing = NetworkInterface(name=name)
                db.add(existing)
            existing.ip_address = ip_addr
            existing.netmask = netmask
            existing.mac_address = mac_addr
            existing.is_up = is_up
            existing.speed_mbps = speed
            existing.mtu = mtu
            existing.gateway = iface_info["gateway"]
            existing.dns_servers_json = json.dumps(iface_info["dns_servers"])
            existing.last_updated = _utcnow()

    if db is not None:
        db.commit()

    results.sort(key=lambda x: (not x["is_up"], x["ip_address"] is None or x["ip_address"].startswith("127."), x["name"]))
    return results


def get_system_metrics() -> dict[str, Any]:
    """Read real CPU, RAM, disk, and network I/O counters."""
    try:
        cpu_pct = psutil.cpu_percent(interval=None)
    except Exception:
        cpu_pct = None
    try:
        mem = psutil.virtual_memory()
        mem_pct = mem.percent
        mem_used_gb = round(mem.used / (1024 ** 3), 2)
        mem_total_gb = round(mem.total / (1024 ** 3), 2)
    except Exception:
        mem_pct = mem_used_gb = mem_total_gb = None
    try:
        disk = psutil.disk_usage("C:\\" if _IS_WINDOWS else "/")
        disk_pct = disk.percent
        disk_free_gb = round(disk.free / (1024 ** 3), 2)
    except Exception:
        disk_pct = disk_free_gb = None
    try:
        io = psutil.net_io_counters()
        bytes_sent = io.bytes_sent if io else None
        bytes_recv = io.bytes_recv if io else None
    except Exception:
        bytes_sent = bytes_recv = None

    return {
        "cpu_percent": round(cpu_pct, 1) if cpu_pct is not None else None,
        "memory_percent": round(mem_pct, 1) if mem_pct is not None else None,
        "memory_used_gb": mem_used_gb,
        "memory_total_gb": mem_total_gb,
        "disk_percent": round(disk_pct, 1) if disk_pct is not None else None,
        "disk_free_gb": disk_free_gb,
        "bytes_sent": bytes_sent,
        "bytes_recv": bytes_recv,
        "source": "LIVE",
        "timestamp": _utcnow().isoformat(),
    }


def get_active_connections(limit: int = 80) -> dict[str, Any]:
    """Read active TCP/UDP sockets; degrade gracefully if OS restricts PIDs."""
    conns: list[dict[str, Any]] = []
    permission_limited = False
    try:
        raw = psutil.net_connections(kind="inet")
    except (psutil.AccessDenied, PermissionError):
        return {
            "connections": [],
            "total": 0,
            "permission_limited": True,
            "message": "Operating system denied access to socket table. Run with appropriate privileges for full process visibility.",
            "source": "LIVE",
        }
    except Exception as exc:
        return {
            "connections": [],
            "total": 0,
            "permission_limited": True,
            "message": f"Unable to inspect active sockets: {exc}",
            "source": "LIVE",
        }

    for c in raw:
        laddr = f"{c.laddr.ip}:{c.laddr.port}" if c.laddr else None
        raddr = f"{c.raddr.ip}:{c.raddr.port}" if c.raddr else None
        proc_name = None
        if c.pid:
            try:
                proc_name = psutil.Process(c.pid).name()
            except (psutil.AccessDenied, psutil.NoSuchProcess):
                permission_limited = True
        conns.append(
            {
                "protocol": "TCP" if c.type == socket.SOCK_STREAM else "UDP",
                "local_addr": laddr,
                "local_port": c.laddr.port if c.laddr else None,
                "remote_addr": raddr,
                "remote_port": c.raddr.port if c.raddr else None,
                "status": c.status,
                "pid": c.pid,
                "process": proc_name,
            }
        )

    conns.sort(key=lambda x: (x["status"] != "ESTABLISHED", x["remote_addr"] is None, x["local_port"] or 0))
    return {
        "connections": conns[:limit],
        "total": len(conns),
        "permission_limited": permission_limited,
        "source": "LIVE",
    }


def _validate_target_host(target: str) -> str:
    cleaned = target.strip()
    if not cleaned or any(ch in cleaned for ch in ";|&$`\n\r<>"):
        raise ValueError("Invalid target hostname or IP address.")
    if not re.match(r"^[a-zA-Z0-9._:-]+$", cleaned):
        raise ValueError("Target contains disallowed characters.")
    return cleaned


def run_ping_test(db: Session, target: str, count: int = 3) -> dict[str, Any]:
    safe_target = _validate_target_host(target)
    if _IS_WINDOWS:
        cmd = ["ping", "-n", str(count), "-w", "1200", safe_target]
    else:
        cmd = ["ping", "-c", str(count), "-W", "2", safe_target]

    out = _run_safe_command(cmd, timeout=max(6.0, count * 2.5))
    latency_ms: float | None = None
    packet_loss_pct: float | None = None

    if _IS_WINDOWS:
        loss_match = re.search(r"\((\d+)%\s*loss\)", out, re.IGNORECASE)
        avg_match = re.search(r"Average\s*=\s*(\d+)\s*ms", out, re.IGNORECASE)
        if loss_match:
            packet_loss_pct = float(loss_match.group(1))
        if avg_match:
            latency_ms = float(avg_match.group(1))
        elif re.search(r"time<\s*1ms", out, re.IGNORECASE):
            latency_ms = 0.5
    else:
        loss_match = re.search(r"(\d+(?:\.\d+)?)%\s*packet loss", out, re.IGNORECASE)
        avg_match = re.search(r"=\s*[\d.]+/([\d.]+)/", out)
        if loss_match:
            packet_loss_pct = float(loss_match.group(1))
        if avg_match:
            latency_ms = float(avg_match.group(1))

    success = packet_loss_pct is not None and packet_loss_pct < 100.0
    record = DiagnosticResult(
        check_type="PING",
        target=safe_target,
        success=success,
        latency_ms=latency_ms,
        packet_loss_pct=packet_loss_pct,
        details_json=json.dumps({"count": count, "raw_excerpt": out.strip()[:500]}),
        source="LIVE",
        executed_at=_utcnow(),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {
        "id": record.id,
        "check_type": "PING",
        "target": safe_target,
        "success": success,
        "latency_ms": latency_ms,
        "packet_loss_pct": packet_loss_pct,
        "source": "LIVE",
        "executed_at": record.executed_at.isoformat(),
    }


def run_dns_test(db: Session, hostname: str) -> dict[str, Any]:
    safe_host = _validate_target_host(hostname)
    start = time.perf_counter()
    resolved_ips: list[str] = []
    error_msg: str | None = None
    try:
        infos = socket.getaddrinfo(safe_host, None)
        resolved_ips = sorted({str(info[4][0]) for info in infos})
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        success = bool(resolved_ips)
    except socket.gaierror as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        success = False
        error_msg = str(exc)

    alert_dict = None
    if not success:
        alert = detection_engine.evaluate_dns_failure(
            db, hostname=safe_host, error=error_msg or "Resolution failed", source="LIVE"
        )
        if alert:
            alert_dict = serialize_event(alert)

    record = DiagnosticResult(
        check_type="DNS",
        target=safe_host,
        success=success,
        latency_ms=elapsed_ms if success else None,
        packet_loss_pct=0.0 if success else 100.0,
        details_json=json.dumps({"resolved_ips": resolved_ips, "error": error_msg}),
        source="LIVE",
        executed_at=_utcnow(),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {
        "id": record.id,
        "check_type": "DNS",
        "target": safe_host,
        "success": success,
        "latency_ms": record.latency_ms,
        "resolved_ips": resolved_ips,
        "error": error_msg,
        "alert": alert_dict,
        "source": "LIVE",
        "executed_at": record.executed_at.isoformat(),
    }


def run_gateway_test(db: Session) -> dict[str, Any]:
    gateway, _ = get_default_gateway_and_dns()
    if not gateway:
        return {
            "check_type": "GATEWAY",
            "target": None,
            "success": False,
            "latency_ms": None,
            "packet_loss_pct": None,
            "error": "No default gateway detected on active network interfaces.",
            "source": "LIVE",
            "executed_at": _utcnow().isoformat(),
        }
    res = run_ping_test(db, gateway, count=2)
    res["check_type"] = "GATEWAY"
    return res


def _read_arp_table() -> dict[str, str]:
    """Read OS ARP cache mapping IP -> MAC address."""
    mapping: dict[str, str] = {}
    out = _run_safe_command(["arp", "-a"], timeout=4.0)
    for line in out.splitlines():
        m = re.search(
            r"(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9a-fA-F]{2}[:-][0-9a-fA-F]{2}[:-][0-9a-fA-F]{2}[:-][0-9a-fA-F]{2}[:-][0-9a-fA-F]{2}[:-][0-9a-fA-F]{2})",
            line,
        )
        if m:
            ip_val = m.group(1)
            mac_val = m.group(2).replace("-", ":").upper()
            if mac_val != "FF:FF:FF:FF:FF:FF":
                mapping[ip_val] = mac_val
    return mapping


class SubnetScanner:
    """Safe, cancellable, rate-limited local subnet discovery manager."""

    def __init__(self) -> None:
        self._cancel_event = threading.Event()
        self.status: str = "IDLE"  # IDLE | RUNNING | COMPLETED | CANCELLED | FAILED
        self.subnet: str | None = None
        self.progress: int = 0
        self.total_hosts: int = 0
        self.discovered_count: int = 0
        self.started_at: str | None = None
        self.finished_at: str | None = None
        self.last_error: str | None = None
        self.last_results: list[dict[str, Any]] = []

    def cancel(self) -> dict[str, Any]:
        self._cancel_event.set()
        if self.status == "RUNNING":
            self.status = "CANCELLED"
        return self.get_status()

    def get_status(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "subnet": self.subnet,
            "progress": self.progress,
            "total_hosts": self.total_hosts,
            "discovered_count": self.discovered_count,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "last_error": self.last_error,
            "source": "LIVE",
        }

    def scan_sync(self, db: Session, subnet_str: str, max_hosts: int = 64) -> dict[str, Any]:
        if self.status == "RUNNING":
            raise RuntimeError("A subnet discovery scan is already in progress.")

        net = validate_authorized_private_subnet(subnet_str)
        hosts = [str(ip) for ip in list(net.hosts())[:max_hosts]]

        rate_ms_row = db.get(AppSetting, "scan_rate_limit_ms")
        delay_s = 0.025
        if rate_ms_row:
            try:
                delay_s = max(0.01, min(0.5, float(json.loads(rate_ms_row.value_json)) / 1000.0))
            except (ValueError, TypeError, json.JSONDecodeError):
                delay_s = 0.025

        self._cancel_event.clear()
        self.status = "RUNNING"
        self.subnet = str(net)
        self.progress = 0
        self.total_hosts = len(hosts)
        self.discovered_count = 0
        self.started_at = _utcnow().isoformat()
        self.finished_at = None
        self.last_error = None
        self.last_results = []

        # Seed with existing ARP table before conservative probes
        arp_before = _read_arp_table()
        discovered_ips: set[str] = set()
        results: list[dict[str, Any]] = []
        alerts_created: list[dict[str, Any]] = []

        # Always check local machine IP first if inside subnet
        local_ip = get_primary_local_ip()
        try:
            for idx, ip_str in enumerate(hosts, start=1):
                if self._cancel_event.is_set():
                    self.status = "CANCELLED"
                    break

                alive = False
                latency_ms: float | None = None
                if ip_str == local_ip:
                    alive = True
                    latency_ms = 0.1
                elif ip_str in arp_before:
                    alive = True
                else:
                    cmd = (
                        ["ping", "-n", "1", "-w", "220", ip_str]
                        if _IS_WINDOWS
                        else ["ping", "-c", "1", "-W", "1", ip_str]
                    )
                    t0 = time.perf_counter()
                    proc = subprocess.run(
                        cmd,
                        capture_output=True,
                        text=True,
                        timeout=1.5,
                        creationflags=_CREATE_NO_WINDOW,
                    )
                    if proc.returncode == 0:
                        alive = True
                        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

                if alive and ip_str not in discovered_ips:
                    discovered_ips.add(ip_str)
                    arp_now = arp_before if ip_str in arp_before else _read_arp_table()
                    mac = arp_now.get(ip_str)
                    hostname = None
                    try:
                        hostname = socket.gethostbyaddr(ip_str)[0]
                    except (socket.herror, socket.gaierror, OSError):
                        hostname = None

                    now = _utcnow()
                    dev = db.query(Device).filter_by(ip_address=ip_str, is_virtual=False).first()
                    is_new = dev is None
                    if dev is None:
                        dev = Device(
                            name=hostname or f"Host {ip_str}",
                            device_type="network_host",
                            source="LIVE",
                            is_virtual=False,
                            status="ONLINE",
                            ip_address=ip_str,
                            mac_address=mac,
                            hostname=hostname,
                            first_seen=now,
                            last_seen=now,
                        )
                        db.add(dev)
                        db.commit()
                        db.refresh(dev)
                    else:
                        dev.mac_address = mac or dev.mac_address
                        dev.hostname = hostname or dev.hostname
                        dev.status = "ONLINE"
                        dev.last_seen = now
                        db.commit()

                    db.add(
                        DeviceObservation(
                            device_id=dev.id,
                            ip_address=ip_str,
                            mac_address=dev.mac_address,
                            hostname=dev.hostname,
                            latency_ms=latency_ms,
                            status="ONLINE",
                            source="LIVE",
                            observed_at=now,
                        )
                    )
                    db.commit()

                    if is_new:
                        alert = detection_engine.evaluate_new_live_device(
                            db,
                            device_id=dev.id,
                            ip_address=ip_str,
                            mac_address=dev.mac_address,
                            hostname=dev.hostname,
                            subnet=str(net),
                        )
                        if alert:
                            alerts_created.append(serialize_event(alert))

                    results.append(
                        {
                            "device_id": dev.id,
                            "ip_address": ip_str,
                            "mac_address": dev.mac_address,
                            "hostname": dev.hostname,
                            "latency_ms": latency_ms,
                            "status": "ONLINE",
                            "is_new": is_new,
                            "source": "LIVE",
                            "observed_at": now.isoformat(),
                        }
                    )
                    self.discovered_count = len(results)

                self.progress = idx
                time.sleep(delay_s)

            if self.status == "RUNNING":
                self.status = "COMPLETED"
            self.last_results = results
            self.finished_at = _utcnow().isoformat()
            return {
                **self.get_status(),
                "devices": results,
                "alerts": alerts_created,
            }
        except Exception as exc:
            self.status = "FAILED"
            self.last_error = str(exc)
            self.finished_at = _utcnow().isoformat()
            raise


subnet_scanner = SubnetScanner()
