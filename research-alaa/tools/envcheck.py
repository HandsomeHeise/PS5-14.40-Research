#!/usr/bin/env python3
"""Read-only pre-flight check for the PS5 guide-browser test environment.

It verifies, without touching the console:

* Python / Node versions used by the offline tools;
* which TCP/UDP ports this host is listening on (from /proc/net, no ss needed);
* whether the research HTTPS server answers and serves a complete guide tree;
* whether the console is present in the ARP table and accepts a TCP connection.

Nothing is started, stopped, written or sent to the console beyond a TCP
handshake.  Exit codes: 0 = all checks pass, 1 = at least one check failed,
2 = the repository layout is not usable.

Usage:
    python3 tools/envcheck.py
    python3 tools/envcheck.py --host 192.168.1.12 --port 443 --console 192.168.1.60
    python3 tools/envcheck.py --json
"""

from __future__ import annotations

import argparse
import http.client
import json
from pathlib import Path
import re
import socket
import ssl
import sys

TOOL_VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parents[1]
SITE_INDEX = Path("exploit/host/document/en/ps5/index.html")
SITE_PREFIX = "/document/en/ps5"
ANCHOR = re.compile(r"""<a\s+href="([^"]+)"[^>]*>(.*?)</a>""", re.S)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def parse_proc_net(path: Path, listen_state: str) -> list[dict]:
    """Return listening sockets from a /proc/net/{tcp,udp} table."""
    if not path.is_file():
        return []
    out = []
    for line in read_text(path).splitlines()[1:]:
        parts = line.split()
        if len(parts) < 4 or parts[3] != listen_state:
            continue
        addr_hex, port_hex = parts[1].split(":")
        octets = [int(addr_hex[i:i + 2], 16) for i in (6, 4, 2, 0)]
        out.append({
            "address": ".".join(str(o) for o in octets),
            "port": int(port_hex, 16),
        })
    return out


def arp_state(proc_arp: Path, address: str) -> str | None:
    """REACHABLE when the ARP entry is complete, INCOMPLETE otherwise.

    /proc/net/arp has no state column; ATF_COM (0x2) in the Flags field means
    the MAC is resolved.  An all-zero HW address with flags 0x0 is an entry
    the kernel is still trying to resolve.
    """
    if not proc_arp.is_file():
        return None
    for line in read_text(proc_arp).splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 4 and parts[0] == address:
            try:
                flags = int(parts[2], 16)
            except ValueError:
                return "UNKNOWN"
            return "REACHABLE" if flags & 0x2 else "INCOMPLETE"
    return None


def tcp_open(host: str, port: int, timeout: float = 1.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def fetch(url: str, timeout: float = 4.0) -> tuple[int, bytes]:
    """Fetch one URL, accepting the server's self-signed certificate."""
    if url.startswith("https://"):
        hostport, _, path = url[len("https://"):].partition("/")
        host, _, port = hostport.partition(":")
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        conn = http.client.HTTPSConnection(host, int(port or 443), timeout=timeout, context=ctx)
    elif url.startswith("http://"):
        hostport, _, path = url[len("http://"):].partition("/")
        host, _, port = hostport.partition(":")
        conn = http.client.HTTPConnection(host, int(port or 80), timeout=timeout)
    else:
        raise ValueError("unsupported scheme: %s" % url)
    try:
        conn.request("GET", "/" + path, headers={"Host": host, "User-Agent": "envcheck"})
        resp = conn.getresponse()
        return resp.status, resp.read()
    finally:
        conn.close()


def parse_entries(index_text: str) -> list[dict]:
    return [
        {"href": href, "label": re.sub(r"<[^>]+>", "", label).strip()}
        for href, label in ANCHOR.findall(index_text)
    ]


def check_site(base: str, entries: list[dict], fetcher=fetch) -> list[dict]:
    results = []
    for entry in entries:
        url = "%s/%s" % (base.rstrip("/"), entry["href"])
        try:
            status, body = fetcher(url)
            results.append({
                "href": entry["href"],
                "url": url,
                "status": status,
                "bytes": len(body),
                "ok": status == 200 and len(body) > 0,
            })
        except Exception as exc:  # noqa: BLE001 - report, never raise
            results.append({
                "href": entry["href"],
                "url": url,
                "status": None,
                "bytes": 0,
                "ok": False,
                "error": "%s: %s" % (type(exc).__name__, exc),
            })
    return results


def check(root: Path, host: str, port: int, console: str, probe_console: bool,
          base_path: str = SITE_PREFIX) -> dict:
    index = root / SITE_INDEX
    report: dict = {
        "tool": "envcheck",
        "version": TOOL_VERSION,
        "root": str(root),
        "site_index": str(index),
        "layout_ok": index.is_file(),
        "listeners_tcp": [],
        "listeners_udp": [],
        "dns_listening": False,
        "site": {"base": "https://%s:%d%s" % (host, port, base_path.rstrip("/")), "entries": [], "all_ok": False},
        "console": {"address": console, "arp": None, "tcp80": None, "tcp443": None, "probed": probe_console},
    }
    if not report["layout_ok"]:
        return report

    report["listeners_tcp"] = parse_proc_net(Path("/proc/net/tcp"), "0A") + \
        parse_proc_net(Path("/proc/net/tcp6"), "0A")
    report["listeners_udp"] = parse_proc_net(Path("/proc/net/udp"), "07")
    report["dns_listening"] = any(s["port"] == 53 for s in report["listeners_udp"])

    if tcp_open(host, port):
        entries = parse_entries(read_text(index))
        results = check_site(report["site"]["base"], entries)
        report["site"]["entries"] = results
        report["site"]["all_ok"] = bool(results) and all(r["ok"] for r in results)
    else:
        report["site"]["error"] = "no TCP listener at %s:%d" % (host, port)

    report["console"]["arp"] = arp_state(Path("/proc/net/arp"), console)
    if probe_console:
        report["console"]["tcp80"] = tcp_open(console, 80)
        report["console"]["tcp443"] = tcp_open(console, 443)
    return report


def render(report: dict) -> int:
    failures = []
    print("== layout ==")
    print("  site index: %s %s" % (report["site_index"], "ok" if report["layout_ok"] else "MISSING"))
    if not report["layout_ok"]:
        return 2

    print("\n== listeners (this host) ==")
    for sock in report["listeners_tcp"]:
        print("  tcp %-15s :%d" % (sock["address"], sock["port"]))
    for sock in report["listeners_udp"]:
        print("  udp %-15s :%d" % (sock["address"], sock["port"]))
    print("  dns on udp/53: %s" % ("yes" if report["dns_listening"] else "no"))

    print("\n== served guide ==")
    site = report["site"]
    if "error" in site:
        print("  FAIL %s" % site["error"])
        failures.append("server")
    else:
        for entry in site["entries"]:
            state = "ok  " if entry["ok"] else "FAIL"
            if not entry["ok"]:
                failures.append(entry["href"])
            print("  %s %-3s %-6s %s" % (state, entry["status"], "%dB" % entry["bytes"], entry["href"]))

    print("\n== console ==")
    con = report["console"]
    print("  address: %s" % con["address"])
    print("  arp:     %s" % (con["arp"] or "no entry"))
    if con["probed"]:
        print("  tcp/80:  %s" % ("open" if con["tcp80"] else "no"))
        print("  tcp/443: %s" % ("open" if con["tcp443"] else "no"))
    host_ok = not failures and report["site"].get("all_ok", False)
    console_ok = con["arp"] == "REACHABLE" or not con["probed"]
    if not console_ok:
        print("  note: the console does not answer ARP; console-side tests are blocked.")

    print("\nhost:    %s" % ("PASS" if host_ok else "FAIL"))
    print("console: %s" % ("BLOCKED" if not console_ok else ("PASS" if con["probed"] else "not probed")))
    ok = host_ok and console_ok
    print("result:  %s" % ("PASS" if ok else "NEEDS ATTENTION"))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--host", default="192.168.1.12", help="server bind address to verify")
    ap.add_argument("--port", type=int, default=443)
    ap.add_argument("--console", default="192.168.1.60")
    ap.add_argument("--base-path", default=SITE_PREFIX, help="URL path of the guide index")
    ap.add_argument("--no-console-probe", action="store_true", help="skip TCP handshakes to the console")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    report = check(Path(args.root).resolve(), args.host, args.port, args.console,
                   not args.no_console_probe, args.base_path)
    if args.json:
        json.dump(report, sys.stdout, indent=2, sort_keys=True)
        sys.stdout.write("\n")
        return 0 if report["layout_ok"] else 2
    return render(report)


if __name__ == "__main__":
    sys.exit(main())
