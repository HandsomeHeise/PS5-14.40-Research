#!/usr/bin/env python3
"""Tests for tools/envcheck.py. No console, no real network, no TLS server."""

import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import envcheck  # noqa: E402

# /proc/net/tcp: local_address is little-endian hex; 0100007F:01BB = 127.0.0.1:443
PROC_TCP = """  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 0100007F:01BB 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 1
   1: 0C01A8C0:0050 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 2
   2: 0100007F:9C40 0100007F:01BB 01 00000000:00000000 00:00000000 00000000  1000        0 3
"""
PROC_UDP = """  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 0C01A8C0:0035 00000000:0000 07 00000000:00000000 00:00000000 00000000  1000        0 4
"""
PROC_ARP = """IP address       HW type     Flags       HW address            Mask     Device
192.168.1.60     0x1         0x0         00:00:00:00:00:00     *        wlo1
192.168.1.1      0x1         0x2         dc:ea:e7:10:21:c7     *        wlo1
"""
INDEX = """<a href="a.html">A</a>
<a href="probes/b.html">B <b>bold</b></a>
"""


class ProcParsingTests(unittest.TestCase):
    def test_only_listening_tcp_sockets(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "tcp"
            p.write_text(PROC_TCP)
            socks = envcheck.parse_proc_net(p, "0A")
        self.assertEqual(socks, [
            {"address": "127.0.0.1", "port": 443},
            {"address": "192.168.1.12", "port": 80},
        ])

    def test_udp_dns_socket_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "udp"
            p.write_text(PROC_UDP)
            socks = envcheck.parse_proc_net(p, "07")
        self.assertEqual(socks, [{"address": "192.168.1.12", "port": 53}])

    def test_missing_proc_file_is_empty_not_an_error(self):
        self.assertEqual(envcheck.parse_proc_net(Path("/nonexistent/proc/net/tcp"), "0A"), [])

    def test_incomplete_arp_state_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "arp"
            p.write_text(PROC_ARP)
            self.assertEqual(envcheck.arp_state(p, "192.168.1.60"), "INCOMPLETE")
            self.assertEqual(envcheck.arp_state(p, "192.168.1.1"), "REACHABLE")
            self.assertIsNone(envcheck.arp_state(p, "192.168.1.99"))


class SiteCheckTests(unittest.TestCase):
    def test_entries_are_parsed_and_tags_stripped(self):
        entries = envcheck.parse_entries(INDEX)
        self.assertEqual([e["href"] for e in entries], ["a.html", "probes/b.html"])
        self.assertEqual(entries[1]["label"], "B bold")

    def test_check_site_marks_status_and_errors(self):
        def fetcher(url):
            if url.endswith("a.html"):
                return 200, b"<html></html>"
            raise ConnectionRefusedError("refused")

        entries = envcheck.parse_entries(INDEX)
        results = envcheck.check_site("https://192.168.1.12:443/document/en/ps5", entries, fetcher)
        self.assertTrue(results[0]["ok"])
        self.assertEqual(results[0]["bytes"], 13)
        self.assertFalse(results[1]["ok"])
        self.assertIn("ConnectionRefusedError", results[1]["error"])

    def test_check_site_flags_empty_200(self):
        results = envcheck.check_site("http://h", [{"href": "x", "label": "x"}], lambda url: (200, b""))
        self.assertFalse(results[0]["ok"])


class TcpTests(unittest.TestCase):
    def test_tcp_open_against_local_listener(self):
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        self.assertTrue(envcheck.tcp_open("127.0.0.1", port))
        srv.close()
        self.assertFalse(envcheck.tcp_open("127.0.0.1", port))


class CliTests(unittest.TestCase):
    def test_missing_site_exits_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(envcheck.main(["--root", tmp, "--no-console-probe"]), 2)

    def test_json_mode_is_serialisable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "exploit/host/document/en/ps5").mkdir(parents=True)
            (root / envcheck.SITE_INDEX).write_text(INDEX)
            import io
            from contextlib import redirect_stdout
            buf = io.StringIO()
            with redirect_stdout(buf):
                # No listener on the chosen port, so site checks are skipped.
                code = envcheck.main(["--root", tmp, "--port", "1", "--no-console-probe", "--json"])
            report = json.loads(buf.getvalue())
        self.assertEqual(code, 0)
        self.assertFalse(report["site"]["all_ok"])
        self.assertIn("error", report["site"])


if __name__ == "__main__":
    unittest.main()
