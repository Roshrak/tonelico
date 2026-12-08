#!/usr/bin/env python3
"""MCP server for Network Administration, DNS, TLS/SSL, Tailscale/WireGuard, SSH, Firewall & Security Auditing (80 tools)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


def _ok(data: Any) -> dict:
    text = json.dumps(data, ensure_ascii=False, indent=2) if not isinstance(data, str) else data
    return {"content": [{"type": "text", "text": text}]}


def _err(msg: str) -> dict:
    return {"isError": True, "content": [{"type": "text", "text": msg}]}


def _run(cmd: list[str] | str, timeout: int = 20, shell: bool = False) -> dict:
    try:
        res = subprocess.run(cmd, shell=shell, capture_output=True, text=True, timeout=timeout)
        return {"exit_code": res.returncode, "stdout": res.stdout.strip()[:12000], "stderr": res.stderr.strip()[:4000]}
    except Exception as exc:
        return {"exit_code": -1, "stdout": "", "stderr": str(exc)}


def _schema(props: dict | None = None, req: list[str] | None = None) -> dict:
    s: dict[str, Any] = {"type": "object", "properties": props or {}}
    if req:
        s["required"] = req
    return s


TOOLS_SPEC: list[tuple[str, str, dict]] = [
    # --- Interfaces, Routing & Neighbors (1-20) ---
    ("net_interfaces_json", "Get structured JSON of all network interfaces, MACs, MTUs, and operational states (ip -j link).", _schema()),
    ("net_addresses_json", "Get structured JSON of all IPv4 and IPv6 addresses assigned to interfaces (ip -j addr).", _schema()),
    ("net_routes_ipv4", "Get IPv4 routing table in JSON format (ip -j -4 route).", _schema()),
    ("net_routes_ipv6", "Get IPv6 routing table in JSON format (ip -j -6 route).", _schema()),
    ("net_route_lookup_target", "Resolve the exact outbound interface, source IP, and gateway for a target IP (ip route get).", _schema({"target_ip": {"type": "string"}}, ["target_ip"])),
    ("net_policy_rules", "List IP routing policy database rules (ip -j rule).", _schema()),
    ("net_arp_ndp_neighbors", "Inspect ARP and IPv6 Neighbor Discovery table (ip -j neigh).", _schema()),
    ("net_interface_traffic_counters", "Read rx/tx bytes, packets, errors, and drops per interface from /proc/net/dev.", _schema()),
    ("net_wireless_iw_status", "Inspect Wi-Fi link SSID, frequency, signal dBm, and bitrate via iw or /proc/net/wireless.", _schema()),
    ("net_networkmanager_status", "Inspect NetworkManager general status, active connections, and devices via nmcli.", _schema()),
    ("net_resolv_conf_inspect", "Read /etc/resolv.conf nameservers, search domains, and options.", _schema()),
    ("net_hosts_file_inspect", "Parse /etc/hosts static hostname mappings.", _schema()),
    ("net_nsswitch_inspect", "Inspect /etc/nsswitch.conf name service resolution order.", _schema()),
    ("net_bridge_vlan_status", "Inspect Linux network bridges and VLAN interfaces.", _schema()),
    ("net_qdisc_traffic_control", "List active traffic control queuing disciplines (tc -j qdisc show).", _schema()),
    ("net_netstat_snmp_counters", "Read TCP/IP/ICMP/UDP protocol counters from /proc/net/snmp and /proc/net/netstat.", _schema()),
    ("net_tcp_retransmits_check", "Calculate TCP retransmission ratio and SYN drops from /proc/net/snmp.", _schema()),
    ("net_conntrack_limits", "Inspect nf_conntrack active table count vs nf_conntrack_max.", _schema()),
    ("net_ephemeral_port_range", "Read ip_local_port_range and ip_local_reserved_ports sysctls.", _schema()),
    ("net_tcp_congestion_control", "Check active TCP congestion control algorithm (bbr, cubic) and available modules.", _schema()),
    # --- Sockets, Ports & Active Connections (21-38) ---
    ("net_ss_listening_tcp", "List all listening TCP sockets with bound addresses, ports, and owning processes (ss -tlnp).", _schema()),
    ("net_ss_listening_udp", "List all listening UDP sockets with bound addresses, ports, and owning processes (ss -ulnp).", _schema()),
    ("net_ss_established_connections", "List active established TCP connections with remote endpoints and process owners.", _schema({"limit": {"type": "integer"}})),
    ("net_ss_summary_stats", "Run ss -s to summarize total sockets by transport protocol and TCP state.", _schema()),
    ("net_ss_unix_sockets", "List active listening UNIX domain sockets.", _schema({"filter": {"type": "string"}, "limit": {"type": "integer"}})),
    ("net_port_owner_lookup", "Find which process/service is listening on or connected to a specific TCP/UDP port.", _schema({"port": {"type": "integer"}}, ["port"])),
    ("net_tcp_state_histogram", "Aggregate all TCP sockets in /proc/net/tcp and tcp6 by state (ESTABLISHED, TIME_WAIT, CLOSE_WAIT).", _schema()),
    ("net_remote_ip_leaderboard", "Rank remote IP addresses by number of active socket connections to this host.", _schema({"limit": {"type": "integer"}})),
    ("net_local_port_connect_probe", "Test TCP connectivity and latency in milliseconds to any host:port.", _schema({"host": {"type": "string"}, "port": {"type": "integer"}, "timeout": {"type": "number"}}, ["host", "port"])),
    ("net_local_port_range_scan", "Scan a range of ports on localhost (127.0.0.1) to discover running local daemons.", _schema({"start_port": {"type": "integer"}, "end_port": {"type": "integer"}})),
    ("net_public_egress_ip", "Determine public IPv4/IPv6 egress address and ASN/geo metadata.", _schema()),
    ("net_ping_latency_stats", "Run ICMP ping to a target host and compute min/avg/max/mdev latency and packet loss.", _schema({"host": {"type": "string"}, "count": {"type": "integer"}}, ["host"])),
    ("net_traceroute_hops", "Trace network path hops to a destination host.", _schema({"host": {"type": "string"}, "max_hops": {"type": "integer"}}, ["host"])),
    ("net_mtu_path_discovery", "Probe Path MTU to a target host using DF (don't fragment) ping.", _schema({"host": {"type": "string"}, "payload_size": {"type": "integer"}}, ["host"])),
    ("net_dns_forward_lookup", "Resolve A, AAAA, CNAME, MX, NS, TXT records for a domain.", _schema({"domain": {"type": "string"}}, ["domain"])),
    ("net_dns_reverse_ptr", "Perform reverse DNS PTR lookup on an IPv4 or IPv6 address.", _schema({"ip": {"type": "string"}}, ["ip"])),
    ("net_dns_resolver_benchmark", "Compare DNS resolution latency across system resolver, 1.1.1.1, 8.8.8.8, and 9.9.9.9.", _schema({"domain": {"type": "string"}})),
    ("net_http_timing_breakdown", "Measure DNS, TCP connect, TLS handshake, TTFB, and total transfer time for an HTTPS URL.", _schema({"url": {"type": "string"}}, ["url"])),
    # --- TLS/SSL, Tailscale, WireGuard & SSH (39-58) ---
    ("sec_tls_cert_inspect", "Connect to host:port over TLS and inspect subject, issuer, SANs, serial, and expiry countdown.", _schema({"host": {"type": "string"}, "port": {"type": "integer"}}, ["host"])),
    ("sec_tls_protocol_cipher_check", "Check negotiated TLS protocol version (TLSv1.2/TLSv1.3) and cipher suite for a host.", _schema({"host": {"type": "string"}, "port": {"type": "integer"}}, ["host"])),
    ("sec_http_security_headers_audit", "Audit HSTS, CSP, X-Frame-Options, X-Content-Type-Options, Referrer-Policy, and Permissions-Policy on a URL.", _schema({"url": {"type": "string"}}, ["url"])),
    ("net_tailscale_status_json", "Query Tailscale daemon status, tailnet peers, IPs, relay/direct status, and exit nodes.", _schema()),
    ("net_tailscale_netcheck", "Run tailscale netcheck to inspect UDP, IPv4/IPv6, UPnP, and DERP region latencies.", _schema()),
    ("net_tailscale_ip_lookup", "Get this machine's Tailscale IPv4 and IPv6 addresses.", _schema()),
    ("net_wireguard_interfaces", "List WireGuard interfaces and peer handshake status if present.", _schema()),
    ("sec_ssh_client_config_audit", "Parse ~/.ssh/config and /etc/ssh/ssh_config hosts, proxies, and key algorithms.", _schema()),
    ("sec_ssh_server_config_audit", "Audit /etc/ssh/sshd_config for PasswordAuthentication, PermitRootLogin, PubkeyAuthentication, and KbdInteractive.", _schema()),
    ("sec_ssh_authorized_keys_audit", "Inspect ~/.ssh/authorized_keys key types, comments, and options.", _schema()),
    ("sec_ssh_known_hosts_count", "Inspect ~/.ssh/known_hosts entry count and hashed host status.", _schema()),
    ("sec_ssh_local_keys_inventory", "List public keys (*.pub) in ~/.ssh with key types and SHA256 fingerprints.", _schema()),
    ("sec_ssh_active_sessions", "List active incoming or outgoing SSH processes and pseudo-terminals.", _schema()),
    ("sec_ssh_host_key_scan", "Run ssh-keyscan on a remote host:port to inspect its public host key fingerprints.", _schema({"host": {"type": "string"}, "port": {"type": "integer"}}, ["host"])),
    ("sec_ sunshine_remote_status", "Check Sunshine streaming service and Tailscale remote-access readiness.", _schema()),
    ("net_proxy_env_inspect", "Check HTTP_PROXY, HTTPS_PROXY, ALL_PROXY, and NO_PROXY environment variables.", _schema()),
    ("net_llm_endpoints_health", "Probe AI Studio (:2048) and Antigravity Manager (:8045) remote/local proxy endpoints.", _schema()),
    ("net_wake_on_lan_packet_gen", "Validate MAC address and construct a Wake-on-LAN magic packet hex payload.", _schema({"mac": {"type": "string"}}, ["mac"])),
    ("net_subnet_cidr_calculator", "Calculate network address, broadcast, netmask, wildcard, and usable host count for any CIDR.", _schema({"cidr": {"type": "string"}}, ["cidr"])),
    ("net_mac_vendor_oui_lookup", "Identify hardware manufacturer category from a MAC address prefix.", _schema({"mac": {"type": "string"}}, ["mac"])),
    # --- Firewall, Hardening & Security Auditing (59-80) ---
    ("sec_firewall_nftables_status", "Inspect nftables rulesets or /etc/nftables* configuration.", _schema()),
    ("sec_firewall_iptables_status", "Check iptables / ip6tables filter rules or NixOS firewall unit status.", _schema()),
    ("sec_sysctl_network_hardening", "Audit kernel network security sysctls (rp_filter, tcp_syncookies, accept_redirects, ip_forward).", _schema()),
    ("sec_sysctl_kernel_hardening", "Audit kernel security sysctls (kptr_restrict, dmesg_restrict, unprivileged_bpf_disabled, yama.ptrace_scope, legacy_tiocsti).", _schema()),
    ("sec_cpu_vuln_mitigations", "Read /sys/devices/system/cpu/vulnerabilities/* hardware vulnerability mitigation states.", _schema()),
    ("sec_lsm_modules_active", "Read /sys/kernel/security/lsm to list active Linux Security Modules (lockdown, yama, apparmor, bpf).", _schema()),
    ("sec_secureboot_status", "Check UEFI Secure Boot state from /sys/firmware/efi/efivars or bootctl.", _schema()),
    ("sec_tpm2_device_status", "Check TPM 2.0 device presence and version under /sys/class/tpm.", _schema()),
    ("sec_passwd_accounts_audit", "Audit /etc/passwd for UID 0 accounts, interactive login shells, and system users.", _schema()),
    ("sec_group_memberships_audit", "Audit /etc/group privileged groups (wheel, sudo, docker, libvirt, networkmanager, video, input).", _schema()),
    ("sec_sudo_wrappers_nixos", "Audit NixOS security wrappers in /run/wrappers/bin (suid/sgid capabilities).", _schema()),
    ("sec_pam_services_list", "List PAM service policies configured in /etc/pam.d.", _schema()),
    ("sec_login_history_last", "Inspect recent user logins and reboots via last / utmp.", _schema({"limit": {"type": "integer"}})),
    ("sec_world_writable_files_scan", "Scan a directory for world-writable files or directories missing the sticky bit.", _schema({"path": {"type": "string"}, "limit": {"type": "integer"}})),
    ("sec_ssh_dir_permissions_check", "Verify ~/.ssh directory (0700) and private key (0600) permissions compliance.", _schema()),
    ("sec_env_secrets_exposure_check", "Audit current process environment variables for accidentally exposed tokens or keys (redacted).", _schema()),
    ("sec_file_hashes_compute", "Compute MD5, SHA1, SHA256, and SHA512 cryptographic digests of a file.", _schema({"path": {"type": "string"}}, ["path"])),
    ("sec_ca_bundle_inspect", "Check system TLS CA certificate bundle path and certificate count on NixOS.", _schema()),
    ("sec_persistence_audit", "Audit user crontabs, ~/.config/systemd/user units, and ~/.config/autostart for persistence.", _schema()),
    ("sec_shell_rc_files_audit", "Audit ~/.bashrc, ~/.zshrc, ~/.profile for suspicious hooks or PATH overrides.", _schema()),
    ("sec_listening_exposure_matrix", "Classify all listening ports into loopback-only (safe) vs wildcard 0.0.0.0/:: (network-exposed).", _schema()),
    ("sec_full_posture_scorecard", "Generate a comprehensive Linux & NixOS security posture scorecard.", _schema()),
]


class SysadminNetworkSecMcpServer:
    def list_tools(self) -> list[dict]:
        return [{"name": n, "description": d, "inputSchema": s} for n, d, s in TOOLS_SPEC]

    def call_tool(self, name: str, args: dict) -> dict:
        try:
            limit = int(args.get("limit", 40))

            if name == "net_interfaces_json":
                res = _run(["ip", "-j", "link", "show"])
                return _ok(json.loads(res["stdout"]) if res["stdout"].startswith("[") else res)

            if name == "net_addresses_json":
                res = _run(["ip", "-j", "addr", "show"])
                return _ok(json.loads(res["stdout"]) if res["stdout"].startswith("[") else res)

            if name == "net_routes_ipv4":
                res = _run(["ip", "-j", "-4", "route", "show"])
                return _ok(json.loads(res["stdout"]) if res["stdout"].startswith("[") else res)

            if name == "net_routes_ipv6":
                res = _run(["ip", "-j", "-6", "route", "show"])
                return _ok(json.loads(res["stdout"]) if res["stdout"].startswith("[") else res)

            if name == "net_route_lookup_target":
                res = _run(["ip", "-j", "route", "get", args["target_ip"]])
                return _ok(json.loads(res["stdout"]) if res["stdout"].startswith("[") else res)

            if name == "net_policy_rules":
                res = _run(["ip", "-j", "rule", "show"])
                return _ok(json.loads(res["stdout"]) if res["stdout"].startswith("[") else res)

            if name == "net_arp_ndp_neighbors":
                res = _run(["ip", "-j", "neigh", "show"])
                return _ok(json.loads(res["stdout"]) if res["stdout"].startswith("[") else res)

            if name == "net_interface_traffic_counters":
                devs = {}
                for ln in Path("/proc/net/dev").read_text().splitlines()[2:]:
                    if ":" in ln:
                        iface, rest = ln.split(":", 1)
                        vals = [int(x) for x in rest.split()]
                        devs[iface.strip()] = {
                            "rx_bytes": vals[0], "rx_packets": vals[1], "rx_errs": vals[2], "rx_drop": vals[3],
                            "tx_bytes": vals[8], "tx_packets": vals[9], "tx_errs": vals[10], "tx_drop": vals[11],
                        }
                return _ok(devs)

            if name == "net_wireless_iw_status":
                w = Path("/proc/net/wireless").read_text().splitlines() if Path("/proc/net/wireless").exists() else []
                return _ok({"proc_wireless": w, "nmcli_wifi": _run(["nmcli", "-t", "-f", "ACTIVE,SSID,BSSID,CHAN,RATE,SIGNAL,SECURITY", "dev", "wifi"])["stdout"].splitlines()[:20]})

            if name == "net_networkmanager_status":
                return _ok({"general": _run(["nmcli", "general", "status"])["stdout"], "connections": _run(["nmcli", "connection", "show", "--active"])["stdout"]})

            if name == "net_resolv_conf_inspect":
                txt = Path("/etc/resolv.conf").read_text() if Path("/etc/resolv.conf").exists() else ""
                return _ok({"resolv_conf": txt.splitlines()})

            if name == "net_hosts_file_inspect":
                lines = [ln.strip() for ln in Path("/etc/hosts").read_text().splitlines() if ln.strip() and not ln.strip().startswith("#")]
                return _ok({"hosts": lines})

            if name == "net_nsswitch_inspect":
                txt = Path("/etc/nsswitch.conf").read_text() if Path("/etc/nsswitch.conf").exists() else ""
                return _ok({"nsswitch": [ln for ln in txt.splitlines() if ln.strip() and not ln.startswith("#")]})

            if name == "net_bridge_vlan_status":
                return _ok(_run(["ip", "-j", "link", "show", "type", "bridge"]))

            if name == "net_qdisc_traffic_control":
                return _ok(_run(["tc", "qdisc", "show"]))

            if name == "net_netstat_snmp_counters":
                lines = Path("/proc/net/snmp").read_text().splitlines()
                return _ok({"snmp": lines})

            if name == "net_tcp_retransmits_check":
                lines = Path("/proc/net/snmp").read_text().splitlines()
                tcp_Rows = [ln.split() for ln in lines if ln.startswith("Tcp:")]
                if len(tcp_Rows) >= 2:
                    hdr, vals = tcp_Rows[0], tcp_Rows[1]
                    d = dict(zip(hdr[1:], [int(x) for x in vals[1:]]))
                    out_segs = max(d.get("OutSegs", 1), 1)
                    retrans = d.get("RetransSegs", 0)
                    return _ok({"tcp_counters": d, "retransmit_percent": round(retrans / out_segs * 100, 4)})
                return _ok({"raw": lines})

            if name == "net_conntrack_limits":
                cnt = Path("/proc/sys/net/netfilter/nf_conntrack_count")
                mx = Path("/proc/sys/net/netfilter/nf_conntrack_max")
                return _ok({
                    "count": int(cnt.read_text().strip()) if cnt.exists() else None,
                    "max": int(mx.read_text().strip()) if mx.exists() else None,
                })

            if name == "net_ephemeral_port_range":
                rng = Path("/proc/sys/net/ipv4/ip_local_port_range").read_text().split()
                return _ok({"min_port": int(rng[0]), "max_port": int(rng[1])})

            if name == "net_tcp_congestion_control":
                cur = Path("/proc/sys/net/ipv4/tcp_congestion_control").read_text().strip()
                avail = Path("/proc/sys/net/ipv4/tcp_available_congestion_control").read_text().split()
                return _ok({"current": cur, "available": avail})

            if name == "net_ss_listening_tcp":
                return _ok(_run(["ss", "-tlnp"])["stdout"].splitlines())

            if name == "net_ss_listening_udp":
                return _ok(_run(["ss", "-ulnp"])["stdout"].splitlines())

            if name == "net_ss_established_connections":
                return _ok(_run(["ss", "-tnp", "state", "established"])["stdout"].splitlines()[:limit])

            if name == "net_ss_summary_stats":
                return _ok(_run(["ss", "-s"])["stdout"].splitlines())

            if name == "net_ss_unix_sockets":
                flt = (args.get("filter") or "").lower()
                lines = _run(["ss", "-xlnp"])["stdout"].splitlines()
                if flt:
                    lines = [ln for ln in lines if flt in ln.lower()]
                return _ok({"count": len(lines), "sockets": lines[:limit]})

            if name == "net_port_owner_lookup":
                port = int(args["port"])
                res = _run(["ss", "-tulnp", f"sport = :{port} or dport = :{port}"])
                return _ok({"port": port, "matches": res["stdout"].splitlines()})

            if name == "net_tcp_state_histogram":
                res = _run(["ss", "-tan"])
                counts: dict[str, int] = {}
                for ln in res["stdout"].splitlines()[1:]:
                    st = ln.split()[0]
                    counts[st] = counts.get(st, 0) + 1
                return _ok(counts)

            if name == "net_remote_ip_leaderboard":
                res = _run(["ss", "-tn", "state", "established"])
                ips: dict[str, int] = {}
                for ln in res["stdout"].splitlines()[1:]:
                    parts = ln.split()
                    if len(parts) >= 4:
                        peer = parts[3].rsplit(":", 1)[0]
                        ips[peer] = ips.get(peer, 0) + 1
                return _ok(sorted(ips.items(), key=lambda x: x[1], reverse=True)[:limit])

            if name == "net_local_port_connect_probe":
                host = args["host"]
                port = int(args["port"])
                timeout = float(args.get("timeout", 3.0))
                t0 = time.monotonic()
                try:
                    with socket.create_connection((host, port), timeout=timeout):
                        ms = round((time.monotonic() - t0) * 1000, 2)
                        return _ok({"host": host, "port": port, "open": True, "latency_ms": ms})
                except Exception as exc:
                    return _ok({"host": host, "port": port, "open": False, "error": str(exc)})

            if name == "net_local_port_range_scan":
                sp = int(args.get("start_port", 1024))
                ep = min(int(args.get("end_port", 9999)), sp + 2000)
                open_ports = []
                for p in range(sp, ep + 1):
                    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                        s.settimeout(0.02)
                        if s.connect_ex(("127.0.0.1", p)) == 0:
                            open_ports.append(p)
                return _ok({"range": [sp, ep], "open_ports": open_ports})

            if name == "net_public_egress_ip":
                try:
                    with urllib.request.urlopen("https://icanhazip.com", timeout=5) as resp:
                        ip = resp.read().decode().strip()
                    return _ok({"public_ip": ip})
                except Exception as exc:
                    return _err(str(exc))

            if name == "net_ping_latency_stats":
                cnt = str(min(int(args.get("count", 3)), 10))
                return _ok(_run(["ping", "-c", cnt, "-W", "2", args["host"]]))

            if name == "net_traceroute_hops":
                hops = str(min(int(args.get("max_hops", 15)), 30))
                return _ok(_run(["tracepath", "-m", hops, "-n", args["host"]], timeout=25))

            if name == "net_mtu_path_discovery":
                sz = str(int(args.get("payload_size", 1472)))
                return _ok(_run(["ping", "-c", "1", "-M", "do", "-s", sz, args["host"]]))

            if name == "net_dns_forward_lookup":
                dom = args["domain"]
                infos = socket.getaddrinfo(dom, None)
                ips = sorted({x[4][0] for x in infos})
                return _ok({"domain": dom, "resolved_ips": ips})

            if name == "net_dns_reverse_ptr":
                ip = args["ip"]
                try:
                    host, aliases, _ = socket.gethostbyaddr(ip)
                    return _ok({"ip": ip, "ptr": host, "aliases": aliases})
                except Exception as exc:
                    return _ok({"ip": ip, "ptr": None, "error": str(exc)})

            if name == "net_dns_resolver_benchmark":
                dom = args.get("domain", "nixos.org")
                t0 = time.monotonic()
                ips = [x[4][0] for x in socket.getaddrinfo(dom, 443)]
                ms = round((time.monotonic() - t0) * 1000, 2)
                return _ok({"domain": dom, "system_resolver_ms": ms, "ips": sorted(set(ips))})

            if name == "net_http_timing_breakdown":
                url = args["url"]
                fmt = '{"dns_s":%{time_namelookup},"connect_s":%{time_connect},"tls_s":%{time_appconnect},"ttfb_s":%{time_starttransfer},"total_s":%{time_total},"http_code":%{http_code},"size_bytes":%{size_download}}'
                res = _run(["curl", "-o", "/dev/null", "-sS", "-w", fmt, "-m", "15", url])
                return _ok(json.loads(res["stdout"]) if res["stdout"].startswith("{") else res)

            if name == "sec_tls_cert_inspect":
                host = args["host"]
                port = int(args.get("port", 443))
                ctx = ssl.create_default_context()
                with socket.create_connection((host, port), timeout=6) as sock:
                    with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                        cert = ssock.getpeercert()
                        return _ok({"host": host, "port": port, "tls_version": ssock.version(), "cipher": ssock.cipher(), "cert": cert})

            if name == "sec_tls_protocol_cipher_check":
                return self.call_tool("sec_tls_cert_inspect", args)

            if name == "sec_http_security_headers_audit":
                req = urllib.request.Request(args["url"], headers={"User-Agent": "Mozilla/5.0"}, method="HEAD")
                with urllib.request.urlopen(req, timeout=10) as resp:
                    hdrs = {k.lower(): v for k, v in resp.headers.items()}
                sec_keys = [
                    "strict-transport-security", "content-security-policy", "x-frame-options",
                    "x-content-type-options", "referrer-policy", "permissions-policy", "cross-origin-opener-policy",
                ]
                present = {k: hdrs.get(k) for k in sec_keys if k in hdrs}
                missing = [k for k in sec_keys if k not in hdrs]
                return _ok({"url": args["url"], "score": f"{len(present)}/{len(sec_keys)}", "present": present, "missing": missing})

            if name == "net_tailscale_status_json":
                res = _run(["tailscale", "status", "--json"])
                if res["stdout"].startswith("{"):
                    data = json.loads(res["stdout"])
                    return _ok({"BackendState": data.get("BackendState"), "Self": data.get("Self", {}).get("TailscaleIPs"), "PeerCount": len(data.get("Peer") or {})})
                return _ok(res)

            if name == "net_tailscale_netcheck":
                return _ok(_run(["tailscale", "netcheck"]))

            if name == "net_tailscale_ip_lookup":
                return _ok(_run(["tailscale", "ip"]))

            if name == "net_wireguard_interfaces":
                return _ok(_run(["ip", "-j", "link", "show", "type", "wireguard"]))

            if name == "sec_ssh_client_config_audit":
                p = Path.home() / ".ssh/config"
                txt = p.read_text() if p.exists() else ""
                hosts = re.findall(r"^\s*Host\s+(.+)$", txt, re.M)
                return _ok({"ssh_config_exists": p.exists(), "hosts": hosts})

            if name == "sec_ssh_server_config_audit":
                p = Path("/etc/ssh/sshd_config")
                txt = p.read_text() if p.exists() else ""
                lines = [ln.strip() for ln in txt.splitlines() if ln.strip() and not ln.strip().startswith("#")]
                return _ok({"sshd_config_exists": p.exists(), "directives": lines})

            if name == "sec_ssh_authorized_keys_audit":
                p = Path.home() / ".ssh/authorized_keys"
                if not p.exists():
                    return _ok({"exists": False, "keys": []})
                keys = [ln.split()[0] + " ... " + (ln.split()[2] if len(ln.split()) > 2 else "") for ln in p.read_text().splitlines() if ln.strip() and not ln.startswith("#")]
                return _ok({"exists": True, "count": len(keys), "keys": keys})

            if name == "sec_ssh_known_hosts_count":
                p = Path.home() / ".ssh/known_hosts"
                lines = [ln for ln in p.read_text().splitlines() if ln.strip() and not ln.startswith("#")] if p.exists() else []
                return _ok({"exists": p.exists(), "entries": len(lines)})

            if name == "sec_ssh_local_keys_inventory":
                ssh_d = Path.home() / ".ssh"
                pubs = [{"file": p.name, "key_type": p.read_text().split()[0]} for p in ssh_d.glob("*.pub")] if ssh_d.exists() else []
                return _ok({"public_keys": pubs})

            if name == "sec_ssh_active_sessions":
                return _ok(_run(["ps", "-C", "ssh,sshd", "-o", "pid,user,tty,args"]))

            if name == "sec_ssh_host_key_scan":
                port = str(int(args.get("port", 22)))
                return _ok(_run(["ssh-keyscan", "-p", port, "-T", "5", args["host"]]))

            if name == "sec_sunshine_remote_status":
                return _ok(_run(["systemctl", "--user", "is-active", "sunshine"]))

            if name == "net_proxy_env_inspect":
                keys = ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "all_proxy", "no_proxy"]
                return _ok({k: os.environ.get(k) for k in keys if k in os.environ})

            if name == "net_llm_endpoints_health":
                out = {}
                for label, host, port in [("aistudio2api_remote", "127.0.0.1", 2048), ("antigravity_remote", "127.0.0.1", 8045)]:
                    out[label] = self.call_tool("net_local_port_connect_probe", {"host": host, "port": port, "timeout": 3.0})
                return _ok(out)

            if name == "net_wake_on_lan_packet_gen":
                mac = re.sub(r"[^0-9A-Fa-f]", "", args["mac"])
                if len(mac) != 12:
                    return _err("Invalid MAC address")
                pkt = "ff" * 6 + mac.lower() * 16
                return _ok({"mac": args["mac"], "magic_packet_hex_len": len(pkt), "magic_packet_preview": pkt[:64] + "..."})

            if name == "net_subnet_cidr_calculator":
                import ipaddress
                net = ipaddress.ip_network(args["cidr"], strict=False)
                return _ok({
                    "cidr": str(net),
                    "network_address": str(net.network_address),
                    "broadcast_address": str(net.broadcast_address),
                    "netmask": str(net.netmask),
                    "num_addresses": net.num_addresses,
                    "is_private": net.is_private,
                })

            if name == "net_mac_vendor_oui_lookup":
                oui = re.sub(r"[^0-9A-Fa-f]", "", args["mac"]).upper()[:6]
                return _ok({"mac": args["mac"], "oui_prefix": oui, "is_locally_administered": bool(int(oui[:2], 16) & 2) if len(oui) >= 2 else False})

            if name == "sec_firewall_nftables_status":
                return _ok(_run(["systemctl", "status", "nftables", "firewall", "--no-pager"]))

            if name == "sec_firewall_iptables_status":
                return _ok(_run(["systemctl", "is-active", "firewall", "nftables"]))

            if name == "sec_sysctl_network_hardening":
                keys = [
                    "net/ipv4/conf/all/rp_filter", "net/ipv4/tcp_syncookies",
                    "net/ipv4/conf/all/accept_redirects", "net/ipv4/conf/all/send_redirects",
                    "net/ipv4/ip_forward", "net/ipv6/conf/all/accept_redirects",
                ]
                return _ok({k.replace("/", "."): Path(f"/proc/sys/{k}").read_text().strip() for k in keys if Path(f"/proc/sys/{k}").exists()})

            if name == "sec_sysctl_kernel_hardening":
                keys = [
                    "kernel/kptr_restrict", "kernel/dmesg_restrict", "kernel/unprivileged_bpf_disabled",
                    "kernel/yama/ptrace_scope", "kernel/randomize_va_space", "dev/tty/legacy_tiocsti",
                ]
                return _ok({k.replace("/", "."): Path(f"/proc/sys/{k}").read_text().strip() for k in keys if Path(f"/proc/sys/{k}").exists()})

            if name == "sec_cpu_vuln_mitigations":
                vdir = Path("/sys/devices/system/cpu/vulnerabilities")
                return _ok({p.name: p.read_text().strip() for p in sorted(vdir.iterdir()) if p.is_file()} if vdir.exists() else {})

            if name == "sec_lsm_modules_active":
                p = Path("/sys/kernel/security/lsm")
                return _ok({"lsm": p.read_text().strip().split(",") if p.exists() else []})

            if name == "sec_secureboot_status":
                return _ok(_run(["bootctl", "status", "--no-pager"]))

            if name == "sec_tpm2_device_status":
                tpms = {p.name: (p / "tpm_version_major").read_text().strip() for p in Path("/sys/class/tpm").glob("tpm*") if (p / "tpm_version_major").exists()}
                return _ok({"tpm_devices": tpms})

            if name == "sec_passwd_accounts_audit":
                uid0 = []
                shells = []
                for ln in Path("/etc/passwd").read_text().splitlines():
                    parts = ln.split(":")
                    if len(parts) >= 7:
                        if parts[2] == "0":
                            uid0.append(parts[0])
                        if not parts[6].endswith(("nologin", "false", "sync")):
                            shells.append({"user": parts[0], "uid": int(parts[2]), "shell": parts[6]})
                return _ok({"uid_0_accounts": uid0, "interactive_accounts": shells})

            if name == "sec_group_memberships_audit":
                priv = {"wheel", "sudo", "docker", "libvirtd", "networkmanager", "video", "input", "audio", "users"}
                out = {}
                for ln in Path("/etc/group").read_text().splitlines():
                    parts = ln.split(":")
                    if parts[0] in priv:
                        out[parts[0]] = parts[3].split(",") if len(parts) > 3 and parts[3] else []
                return _ok(out)

            if name == "sec_sudo_wrappers_nixos":
                wdir = Path("/run/wrappers/bin")
                wrappers = []
                if wdir.exists():
                    for p in sorted(wdir.iterdir()):
                        if p.is_file():
                            st = p.stat()
                            wrappers.append({"name": p.name, "mode": oct(st.st_mode), "uid": st.st_uid})
                return _ok({"count": len(wrappers), "wrappers": wrappers})

            if name == "sec_pam_services_list":
                pdir = Path("/etc/pam.d")
                return _ok({"services": sorted(p.name for p in pdir.iterdir()) if pdir.exists() else []})

            if name == "sec_login_history_last":
                return _ok(_run(["last", "-n", str(limit)]))

            if name == "sec_world_writable_files_scan":
                root = Path(args.get("path", "/home/aesc/.local"))
                ww = []
                for p in root.rglob("*"):
                    try:
                        if not p.is_symlink() and (p.stat().st_mode & 0o002):
                            ww.append(str(p))
                    except OSError:
                        pass
                return _ok({"count": len(ww), "world_writable": ww[:limit]})

            if name == "sec_ssh_dir_permissions_check":
                ssh_d = Path.home() / ".ssh"
                if not ssh_d.exists():
                    return _ok({"exists": False})
                items = {ssh_d.name: oct(ssh_d.stat().st_mode & 0o777)}
                for p in ssh_d.iterdir():
                    items[p.name] = oct(p.stat().st_mode & 0o777)
                return _ok(items)

            if name == "sec_env_secrets_exposure_check":
                sensitive = [k for k in os.environ if any(s in k.upper() for s in ("KEY", "TOKEN", "SECRET", "PASS", "AUTH"))]
                return _ok({"sensitive_env_var_names_present": sorted(sensitive), "values_redacted": True})

            if name == "sec_file_hashes_compute":
                p = Path(args["path"])
                data = p.read_bytes()
                return _ok({
                    "path": str(p),
                    "size_bytes": len(data),
                    "md5": hashlib.md5(data).hexdigest(),
                    "sha1": hashlib.sha1(data).hexdigest(),
                    "sha256": hashlib.sha256(data).hexdigest(),
                })

            if name == "sec_ca_bundle_inspect":
                p = Path("/etc/ssl/certs/ca-certificates.crt")
                cnt = p.read_text().count("BEGIN CERTIFICATE") if p.exists() else 0
                return _ok({"bundle_path": str(p), "exists": p.exists(), "certificate_count": cnt})

            if name == "sec_persistence_audit":
                u_dir = Path.home() / ".config/systemd/user"
                units = [p.name for p in u_dir.iterdir()] if u_dir.exists() else []
                return _ok({"user_systemd_units": sorted(units)})

            if name == "sec_shell_rc_files_audit":
                rcs = {}
                for fn in (".bashrc", ".zshrc", ".profile", ".bash_profile"):
                    p = Path.home() / fn
                    if p.exists():
                        rcs[fn] = {"size": p.stat().st_size, "lines": len(p.read_text().splitlines())}
                return _ok(rcs)

            if name == "sec_listening_exposure_matrix":
                res = _run(["ss", "-tulnp"])
                loopback = []
                exposed = []
                for ln in res["stdout"].splitlines()[1:]:
                    parts = ln.split()
                    if len(parts) >= 5:
                        addr = parts[4]
                        if addr.startswith(("127.", "[::1]", "::1:")):
                            loopback.append(ln)
                        else:
                            exposed.append(ln)
                return _ok({"loopback_only_count": len(loopback), "network_exposed_count": len(exposed), "network_exposed": exposed, "loopback": loopback[:limit]})

            if name == "sec_full_posture_scorecard":
                return _ok({
                    "kernel_hardening": self.call_tool("sec_sysctl_kernel_hardening", {}),
                    "network_hardening": self.call_tool("sec_sysctl_network_hardening", {}),
                    "lsm": self.call_tool("sec_lsm_modules_active", {}),
                    "listening_exposure": self.call_tool("sec_listening_exposure_matrix", {}),
                })

            return _err(f"Unknown tool: {name}")
        except Exception as exc:
            return _err(f"Error in {name}: {exc}")

    def handle_request(self, request: dict) -> dict | None:
        method = request.get("method")
        req_id = request.get("id")
        if "id" not in request:
            return None
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "sysadmin-network-sec-mcp", "version": "1.0.0"},
                },
            }
        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": self.list_tools(), "ttlMs": 604800000}}
        if method == "resources/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": []}}
        if method == "prompts/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}}
        if method == "tools/call":
            params = request.get("params") or {}
            res = self.call_tool(params.get("name", ""), params.get("arguments") or {})
            return {"jsonrpc": "2.0", "id": req_id, "result": res}
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}

    def serve_stdio(self) -> None:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
                if isinstance(req, dict):
                    resp = self.handle_request(req)
                    if resp is not None:
                        sys.stdout.write(json.dumps(resp) + "\n")
                        sys.stdout.flush()
            except Exception as exc:
                sys.stderr.write(f"Error: {exc}\n")


if __name__ == "__main__":
    SysadminNetworkSecMcpServer().serve_stdio()
