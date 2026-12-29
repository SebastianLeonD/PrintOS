"""The MCP server's two safety rules. Skipped where its packages are not installed."""
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integrations/bambu"))
try:
    import lan
    import server
except ImportError:
    lan = server = None


@unittest.skipUnless(server, "needs mcp and paho-mqtt")
class Settings(unittest.TestCase):
    def test_only_print_settings_pass(self):
        existing = {k: "1" for k in ("wall_loops", "outputdir", "export_3mf", "load_settings", "post_process")} | {"speeds": ["1"]}
        known = {"wall_loops": "2", "post_process": "", "speeds": ["1"], "missing": "1"}
        with mock.patch.object(server, "preset", return_value=known):
            self.assertEqual(server.overrides(existing, {"wall_loops": 4}), ["--wall-loops=4"])
            for key in ("outputdir", "export_3mf", "load_settings", "post_process", "speeds", "missing", "-x"):
                with self.subTest(key), self.assertRaises(ValueError):
                    server.overrides(existing, {key: "/tmp/x"})


@unittest.skipUnless(lan and shutil.which("openssl"), "needs paho-mqtt and openssl")
class Certificate(unittest.TestCase):
    def test_only_the_right_printer_gets_the_code(self):
        def ssl_tool(*args):
            subprocess.run(["openssl", *args], cwd=self.d, check=True, capture_output=True)
        with tempfile.TemporaryDirectory() as self.d:
            for ca in ("ca", "other"):
                ssl_tool("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{ca}.key", "-out", f"{ca}.pem",
                         "-subj", f"/CN={ca}", "-days", "2")
            ssl_tool("req", "-newkey", "rsa:2048", "-nodes", "-keyout", "p.key", "-out", "p.csr", "-subj", "/CN=SERIAL1")
            ssl_tool("x509", "-req", "-in", "p.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-out", "p.pem", "-days", "2")
            for serial, ca, allowed in (("SERIAL1", "ca", True), ("SERIAL2", "ca", False), ("SERIAL1", "other", False)):
                with self.subTest(serial=serial, ca=ca):
                    self.assertEqual(self.connects(lan.printer_context(serial, f"{self.d}/{ca}.pem")), allowed)

    def connects(self, context):
        printer = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        printer.load_cert_chain(f"{self.d}/p.pem", f"{self.d}/p.key")
        ours, theirs = socket.socketpair()

        def answer():
            try:
                printer.wrap_socket(theirs, server_side=True).close()
            except OSError:
                theirs.close()
        thread = threading.Thread(target=answer)
        thread.start()
        try:
            context.wrap_socket(ours, server_hostname="192.0.2.1").close()
            return True
        except ssl.SSLError:
            return False
        finally:
            ours.close()
            thread.join(5)
