#!/usr/bin/env python3
"""PS5 14.40 User's Guide research harness.

One process, three jobs:
  * DNS  - answer the User's Guide hostname with this machine's LAN IP,
           NXDOMAIN everything else (keeps the console off PSN / updates).
  * HTTPS/HTTP - serve probes/ for that hostname.
  * Beacons - accept JSON from probes and append it to results/.

Usage (Windows, elevated shell for port 53/443):
    python tools/ps5_guide_host.py
    python tools/ps5_guide_host.py --http-port 8080      # desktop testing too
    python tools/ps5_guide_host.py --dns-port 5353 --https-port 8443 --no-dns

The certificate is generated once into certs/ (self-signed, SAN = --target).
Nothing here exploits anything. It delivers test pages and collects reports.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import ipaddress
import json
import os
import posixpath
import re
import socket
import socketserver
import ssl
import struct
import sys
import threading
import time
import urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROBES = ROOT / "probes"
RESULTS = ROOT / "results"
CERTS = ROOT / "certs"

DEFAULT_TARGET = "manuals.playstation.net"
DEFAULT_TTL = 60
MAX_BODY = 1 << 20          # 1 MiB beacon cap
UA_FIRMWARE_RE = r"PlayStation 5/(\d+\.\d+)"


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

def say(msg: str) -> None:
    print(msg, flush=True)


def ok(msg: str) -> None:
    say("[+] " + msg)


def warn(msg: str) -> None:
    say("[!] " + msg)


def err(msg: str) -> None:
    say("[x] " + msg)


def stamp() -> str:
    return _dt.datetime.now().strftime("%Y%m%d-%H%M%S")


def detect_local_ip() -> str:
    """LAN IP of the interface that would reach the internet. No packet sent."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
        finally:
            s.close()
    except OSError:
        return "127.0.0.1"


def is_ip(value: str) -> str:
    ipaddress.ip_address(value)
    return value


# ---------------------------------------------------------------------------
# certificate
# ---------------------------------------------------------------------------

def ensure_cert(target: str) -> tuple[Path, Path]:
    """Create certs/<target>.pem + key once. Returns (cert, key)."""
    CERTS.mkdir(parents=True, exist_ok=True)
    cert_path = CERTS / f"{target}.pem"
    key_path = CERTS / f"{target}.key.pem"
    if cert_path.exists() and key_path.exists():
        return cert_path, key_path

    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID
    except ImportError:
        err("cryptography missing: pip install cryptography")
        raise SystemExit(2)

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, target)])
    now = _dt.datetime.now(_dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - _dt.timedelta(days=1))
        .not_valid_after(now + _dt.timedelta(days=825))
        .add_extension(
            x509.SubjectAlternativeName([
                x509.DNSName(target),
                x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
            ]),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )

    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    ok(f"generated self-signed cert for {target}")
    return cert_path, key_path


# ---------------------------------------------------------------------------
# beacon sink
# ---------------------------------------------------------------------------

class Beacons:
    """Writes each report, and turns the interesting ones into a console verdict.

    The raw line is always printed. On top of that, known events get one plain
    sentence so you do not have to read JSON on a 9pt terminal to know what the
    console just did.
    """

    def __init__(self, results_dir: Path):
        results_dir.mkdir(parents=True, exist_ok=True)
        self.path = results_dir / f"beacons-{stamp()}.jsonl"
        self._lock = threading.Lock()
        self._fh = open(self.path, "a", encoding="utf-8", buffering=1)
        self.count = 0
        self.firmware = "unknown"
        self.state: dict[str, dict] = {}
        self.seen: list[str] = []
        self.completed: set[str] = set()
        self.crash_file = results_dir / "crashlist.json"
        try:
            loaded = json.loads(self.crash_file.read_text(encoding="utf-8"))
            self.crashes: dict[str, int] = {
                str(k): int(v) for k, v in loaded.items() if str(k)
            }
        except (OSError, ValueError, AttributeError):
            self.crashes = {}

    # -- public ------------------------------------------------------------

    def record(self, entry: dict) -> None:
        probe, event, data = self._unpack(entry)
        with self._lock:
            self.count += 1
            entry["seq"] = self.count
            self._fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
            batch = entry.get("data")
            if event == "batch" and isinstance(batch, list):
                notes = []
                for item in batch:
                    if not isinstance(item, dict):
                        continue
                    p = item.get("probe") or probe
                    e = item.get("event") or "?"
                    d = item.get("data")
                    d = d if isinstance(d, dict) else {"value": d}
                    v = self._verdict(p, e, d)
                    if v:
                        notes.append(v)
                    if p and p not in self.seen:
                        self.seen.append(p)
                verdicts = ("batch", notes)
            else:
                verdicts = (None, [self._verdict(probe, event, data)])
                if probe and probe not in self.seen:
                    self.seen.append(probe)

        if verdicts[0] == "batch":
            say(f"[BEACON] {probe:<22} batch              "
                f"({len(entry.get('data') or [])} events)")
        else:
            self._print_raw(probe, event, entry)
        for line in verdicts[1]:
            if line:
                say(line)

    def session(self) -> dict:
        with self._lock:
            return {
                "firmware": self.firmware,
                "completed": sorted(self.completed),
                "crashes": dict(self.crashes),
                "probes_seen": list(self.seen),
                "beacons": self.count,
            }

    def is_settled(self, probe: str) -> bool:
        """True once a probe either reported done or is blacklisted."""
        with self._lock:
            return probe in self.completed or probe in self.crashes

    def reset(self) -> None:
        with self._lock:
            self.completed.clear()
            self.crashes.clear()
            self.state.clear()
            self.seen.clear()
            self._save_crashes()
        say("[.] session state cleared")

    def _save_crashes(self) -> None:
        """Persist the blacklist so a server restart, or a dead view, keeps it."""
        try:
            self.crash_file.write_text(
                json.dumps(self.crashes, indent=2, sort_keys=True), encoding="utf-8"
            )
        except OSError:
            pass

    def close(self) -> None:
        try:
            self._fh.close()
        except OSError:
            pass

    # -- internals ---------------------------------------------------------

    @staticmethod
    def _unpack(entry: dict) -> tuple[str, str, dict]:
        probe = entry.get("probe") or "?"
        event = entry.get("event") or "?"
        data = entry.get("data")
        if not isinstance(data, dict):
            data = {"value": data}
        return probe, event, data

    def _print_raw(self, probe: str, event: str, entry: dict) -> None:
        body = entry.get("body") or ""
        if isinstance(body, str) and len(body) > 100:
            body = body[:97] + "..."
        say(f"[BEACON] {probe:<22} {event:<18} {body}")

    def _verdict(self, probe: str, event: str, data: dict) -> str:
        """Return a one-line interpretation, or '' when there is nothing to say."""
        st = self.state.setdefault(probe, {"checks": [], "census": [], "done": False})

        if event in ("crash", "crash-suspected"):
            self.crashes[probe] = self.crashes.get(probe, 0) + 1
            self._save_crashes()
            n = self.crashes[probe]
            page = data.get("page") or probe
            return (f"[CRASH]  {page} stopped responding - blacklisted "
                    f"(hit {n}); continuing")

        if event == "boot":
            fw = data.get("fw") or "unknown"
            if fw and fw != "unknown":
                self.firmware = fw
            return f"[FW]     console reports PlayStation 5/{fw}"

        if event == "witness":
            calls = data.get("getterCalls")
            inner = data.get("innerCreated")
            outer = data.get("outerCreated")
            same = data.get("sameObject")
            if calls == 0:
                return ("[VERDICT] canvas: getter NOT evaluated during conversion "
                        "-> this site is not the 14.20 shape")
            if inner and outer and same is False:
                return ("[VERDICT] canvas: UNGUARDED PATH PRESENT - getter re-entered, "
                        "outer call replaced the inner context")
            if inner and outer and same is True:
                return ("[VERDICT] canvas: GUARDED - outer call returned the existing "
                        "context")
            return f"[VERDICT] canvas: unusual result calls={calls} inner={inner} " \
                   f"outer={outer} same={same}"

        if event == "check":
            st["checks"].append(bool(data.get("pass")))
            return ""

        if event == "census":
            hit = bool(data.get("hit")) or "GETTER HIT" in str(data.get("detail") or "")
            st["census"].append(hit)
            return ""

        if event == "done":
            st["done"] = True
            self.completed.add(probe)
            bits = []
            if st["checks"]:
                bits.append(f"compat {sum(st['checks'])}/{len(st['checks'])} pass")
            if st["census"]:
                bits.append(f"getter hits {sum(st['census'])}/{len(st['census'])}")
            detail = (" - " + ", ".join(bits)) if bits else ""
            return f"[DONE]   {probe}{detail}"

        if event == "session-done":
            return self._summary()

        return ""

    def _summary(self) -> str:
        lines = ["", "=" * 62, "  SESSION SUMMARY"]
        lines.append(f"  firmware      {self.firmware}")
        lines.append(f"  probes seen   {', '.join(self.seen) or 'none'}")
        if self.crashes:
            lines.append("  crashed       " + ", ".join(
                f"{k} x{v}" for k, v in self.crashes.items()) + "  (skipped)")
        completed_known = [p for p in ("fingerprint", "canvas-reentry",
                                       "same-type", "fontproxy-reentry",
                                       "jsc-surface")
                           if p in self.completed]
        lines.append(f"  completed     {', '.join(completed_known) or 'none'}")
        canvas = self.state.get("canvas-reentry", {})
        if "canvas-reentry" in self.crashes:
            lines.append("  canvas        crashed before completion - blacklisted, "
                         "use any VERDICT lines above")
        elif canvas.get("done"):
            lines.append("  canvas        run completed - see VERDICT lines above")
        else:
            lines.append("  canvas        NOT RUN")
        checks = self.state.get("compat", {}).get("checks") or []
        if checks:
            lines.append(f"  compat        {sum(checks)}/{len(checks)}")
        census = self.state.get("reentry-census", {}).get("census") or []
        if census:
            lines.append(f"  reentry hits  {sum(census)}/{len(census)}")
        lines.append(f"  beacon log    {self.path}")
        lines.append("=" * 62)
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# DNS
# ---------------------------------------------------------------------------

def parse_dns_query(data: bytes):
    if len(data) < 12:
        return None
    qid, _flags, qdcount = struct.unpack(">HHH", data[:6])
    if qdcount < 1:
        return None
    offset = 12
    labels: list[str] = []
    while offset < len(data):
        length = data[offset]
        if length == 0:
            offset += 1
            break
        if length & 0xC0:
            return None
        offset += 1
        if offset + length > len(data):
            return None
        labels.append(data[offset:offset + length].decode("ascii", "replace"))
        offset += length
    else:
        return None
    if offset + 4 > len(data):
        return None
    return qid, data[12:offset + 4], ".".join(labels).lower()


def dns_reply(qid: int, question: bytes, ip: str | None, ttl: int = DEFAULT_TTL) -> bytes:
    if ip is None:
        flags, answer, ancount = 0x8183, b"", 0   # NXDOMAIN
    else:
        flags = 0x8180
        answer = b"\xc0\x0c" + struct.pack(">HHIH", 1, 1, ttl, 4) + socket.inet_aton(ip)
        ancount = 1
    return struct.pack(">HHHHHH", qid, flags, 1, ancount, 0, 0) + question + answer


class DNSHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        data, sock = self.request
        parsed = parse_dns_query(data)
        if parsed is None:
            return
        qid, question, name = parsed
        srv: "DNSServer" = self.server  # type: ignore[assignment]
        if name == srv.target:
            srv.hits += 1
            say(f"[DNS] {name} -> {srv.ip}   (client {self.client_address[0]})")
            sock.sendto(dns_reply(qid, question, srv.ip), self.client_address)
        else:
            sock.sendto(dns_reply(qid, question, None), self.client_address)


class DNSServer(socketserver.ThreadingUDPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address, target: str, ip: str):
        self.target = target
        self.ip = ip
        self.hits = 0
        super().__init__(address, DNSHandler)


# ---------------------------------------------------------------------------
# HTTP(S)
# ---------------------------------------------------------------------------

# The guide asks for /document/<locale>/ps5/<page>. Only the part after /ps5/
# exists on disk. Locale segment varies (pb, en, gb, ...).
_GUIDE_PREFIX = re.compile(r"^/document/[^/]+/ps5(?=/|$)")

# Probe page -> probe name. Used by the server-side crash watchdog.
PROBE_PAGES = {
    "00-fingerprint.html": "fingerprint",
    "05-api-census.html": "api-census",
    "25-intl-url.html": "intl-oracle",
    "26-array-holes.html": "array-holes",
    "27-dataview-bounds.html": "dataview-bounds",
}

class Handler(SimpleHTTPRequestHandler):
    server_version = "PS5ResearchHarness/1.0"

    extensions_map = {**SimpleHTTPRequestHandler.extensions_map,
                      ".xsl": "application/xml",
                      ".xml": "application/xml"}

    def __init__(self, *args, directory: str | None = None, **kwargs):
        super().__init__(*args, directory=directory or str(PROBES), **kwargs)

    # -- path rewriting ---------------------------------------------------

    def translate_path(self, path: str) -> str:
        """Map guide URLs onto probes/. /document/pb/ps5/x -> /x"""
        raw = path.split("?", 1)[0].split("#", 1)[0]
        try:
            raw = urllib.parse.unquote(raw, errors="surrogatepass")
        except UnicodeDecodeError:
            raw = urllib.parse.unquote(raw)

        m = _GUIDE_PREFIX.match(raw)
        if m:
            raw = raw[m.end():]
            if not raw.startswith("/"):
                raw = "/" + raw

        return super().translate_path(raw)

    def log_message(self, fmt, *args):  # silence stdlib logger
        pass

    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _beacon(self) -> None:
        raw = self.path.split("?", 1)[0]
        try:
            length = min(int(self.headers.get("Content-Length", 0) or 0), MAX_BODY)
        except ValueError:
            length = 0
        body = self.rfile.read(length).decode("utf-8", "replace") if length else ""

        parsed: dict = {}
        if body:
            try:
                candidate = json.loads(body)
                if isinstance(candidate, dict):
                    parsed = candidate
            except json.JSONDecodeError:
                pass

        entry = {
            "ts": _dt.datetime.now().isoformat(timespec="milliseconds"),
            "client": self.client_address[0],
            "ua": self.headers.get("User-Agent", "")[:400],
            "origin": self.headers.get("Origin", ""),
            "path": raw,
            "probe": parsed.get("probe"),
            "event": parsed.get("event"),
            "data": parsed.get("data"),
            "body": "" if parsed else body,
        }
        self.server.beacons.record(entry)  # type: ignore[attr-defined]
        self._json(200, {"ok": True})

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._cors()
        self.send_header("Access-Control-Max-Age", "86400")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self) -> None:
        raw = self.path.split("?", 1)[0]
        if raw == "/api/reset":
            self.server.beacons.reset()  # type: ignore[attr-defined]
            self._json(200, {"ok": True, "reset": True})
            return
        # Every POST is a report; the sink decides what it means.
        self._beacon()

    def do_GET(self) -> None:
        raw = self.path.split("?", 1)[0]

        if raw == "/api/status":
            self._json(200, {
                "beacons": self.server.beacons.count,  # type: ignore[attr-defined]
                "file": str(self.server.beacons.path),  # type: ignore[attr-defined]
            })
            return

        if raw == "/api/session":
            self._json(200, self.server.beacons.session())  # type: ignore[attr-defined]
            return

        if raw.startswith("/beacon/"):
            self._beacon()
            return

        # Deliberately slow XSL resource. The 627 fix skips compiling a
        # stylesheet whose import chain is still loading; 616 compiles it and
        # libxslt frees the imported doc. ?delay=<seconds> controls the stall.
        if raw.startswith("/slow/xsl"):
            query = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            try:
                delay = max(0.0, min(20.0, float(query.get("delay", ["3"])[0])))
            except ValueError:
                delay = 3.0
            time.sleep(delay)
            body = (
                "<?xml version=\"1.0\"?>\n"
                "<xsl:stylesheet version=\"1.0\" "
                "xmlns:xsl=\"http://www.w3.org/1999/XSL/Transform\">\n"
                "  <xsl:template name=\"imported\"><xsl:text>IMPORTED</xsl:text></xsl:template>\n"
                "</xsl:stylesheet>\n"
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/xml")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return

        # Arm the crash watchdog only for the console. A local curl or test fetch
        # of a probe page must not blacklist it.
        if ("PlayStation" in (self.headers.get("User-Agent") or "")
                and raw.startswith("/document/")):
            self._watch_probe(posixpath.basename(raw))
        super().do_GET()

    # -- server-side crash watchdog ---------------------------------------

    def _watch_probe(self, filename: str) -> None:
        """A probe page was requested. If it never reports done, call it a crash.

        This does not depend on the page's JavaScript surviving. It survives a
        total renderer death, a guide reload, and a browser that forgets its
        localStorage.
        """
        probe = PROBE_PAGES.get(filename)
        if probe is None:
            return
        beacons: Beacons = self.server.beacons  # type: ignore[attr-defined]
        if beacons.is_settled(probe):
            return
        grace = getattr(self.server, "crash_grace", 20.0)

        def check() -> None:
            if beacons.is_settled(probe):
                return
            beacons.record({
                "ts": _dt.datetime.now().isoformat(timespec="milliseconds"),
                "client": "server-watchdog",
                "ua": "(server)",
                "origin": "",
                "path": "/watchdog",
                "probe": probe,
                "event": "crash-suspected",
                "data": {"page": filename, "source": "server-watchdog",
                         "grace_s": grace},
                "body": "",
            })

        t = threading.Timer(grace, check)
        t.daemon = True
        t.start()

    def end_headers(self) -> None:
        path = (self.path.split("?", 1)[0] or "").lower()
        # Font files must be cacheable: probe 05 relies on a second FontFace
        # resolving from the memory cache *inside* measureText().
        if path.endswith((".ttf", ".otf", ".woff", ".woff2")):
            self.send_header("Cache-Control", "public, max-age=86400")
        else:
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        super().end_headers()

    def log_request(self, code="-", size="-"):
        ua = self.headers.get("User-Agent", "-")
        say(f"[HTTP] {self.command} {self.path} -> {code}  UA: {ua[:64]}")


def build_server(port: int, beacons: Beacons, host: str = "0.0.0.0",
                 crash_grace: float = 20.0) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    httpd.beacons = beacons          # type: ignore[attr-defined]
    httpd.crash_grace = crash_grace  # type: ignore[attr-defined]
    return httpd


def wrap_tls(httpd: ThreadingHTTPServer, cert: Path, key: Path) -> None:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(certfile=str(cert), keyfile=str(key))
    try:
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    except (ValueError, ssl.SSLError):
        pass
    ctx.set_ciphers("DEFAULT:@SECLEVEL=1")
    httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ip", type=is_ip, default=None,
                   help="IP handed out for the guide host (default: auto-detect LAN IP)")
    p.add_argument("--target", default=DEFAULT_TARGET, help="Hostname to hijack")
    p.add_argument("--dns-port", type=int, default=53)
    p.add_argument("--https-port", type=int, default=443)
    p.add_argument("--http-port", type=int, default=None,
                   help="Extra plain-HTTP port for desktop browser testing (e.g. 8080)")
    p.add_argument("--no-dns", action="store_true")
    p.add_argument("--no-https", action="store_true")
    p.add_argument("--crash-grace", type=float, default=20.0,
                   help="Seconds to wait for a probe's done before calling it a crash "
                        "(default 20)")
    p.add_argument("--cert", type=Path, default=None)
    p.add_argument("--key", type=Path, default=None)
    args = p.parse_args(argv)

    ip = args.ip or detect_local_ip()
    beacons = Beacons(RESULTS)

    say("")
    say("  PS5 14.40 research harness")
    say(f"  target  {args.target}  ->  {ip}")
    say(f"  probes  {PROBES}")
    say(f"  beacons {beacons.path}")
    say("")

    servers: list = []

    if not args.no_dns:
        try:
            dns = DNSServer(("0.0.0.0", args.dns_port), args.target, ip)
        except OSError as exc:
            err(f"DNS bind failed on UDP {args.dns_port}: {exc}")
            warn("port 53 needs an elevated shell, or use --dns-port 5353")
        else:
            threading.Thread(target=dns.serve_forever, daemon=True).start()
            ok(f"DNS on UDP {args.dns_port}")
            servers.append(dns)

    if not args.no_https:
        cert, key = (args.cert, args.key) if args.cert and args.key else ensure_cert(args.target)
        try:
            httpsd = build_server(args.https_port, beacons, crash_grace=args.crash_grace)
        except OSError as exc:
            err(f"HTTPS bind failed on {args.https_port}: {exc}")
        else:
            wrap_tls(httpsd, cert, key)
            threading.Thread(target=httpsd.serve_forever, daemon=True).start()
            ok(f"HTTPS on {args.https_port}")
            servers.append(httpsd)

    if args.http_port is not None:
        try:
            httpd = build_server(args.http_port, beacons, crash_grace=args.crash_grace)
        except OSError as exc:
            err(f"HTTP bind failed on {args.http_port}: {exc}")
        else:
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            ok(f"HTTP on {args.http_port}  -> http://127.0.0.1:{args.http_port}/")
            servers.append(httpd)

    if not servers:
        err("nothing started")
        return 1

    say("")
    say("  On the PS5:")
    say("    Settings > Network > Set Up Internet Connection > Advanced")
    say(f"    DNS: Manual, Primary {ip}, Secondary 0.0.0.0")
    say("    Then Settings > User's Guide")
    say("")
    say("  Ctrl+C to stop. Restore the PS5 DNS to automatic afterwards.")
    say("")

    try:
        while True:
            threading.Event().wait(1)
    except KeyboardInterrupt:
        say("")
        ok(f"stopped after {beacons.count} beacons")
    finally:
        for srv in servers:
            srv.shutdown()
        beacons.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
