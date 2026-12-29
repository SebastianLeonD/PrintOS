"""Read-only status from a Bambu Lab printer on the local network."""
import json
import ssl
from pathlib import Path
from threading import Event

from paho.mqtt.client import CallbackAPIVersion, Client


class PrinterContext(ssl.SSLContext):
    """The certificate names the printer's serial, not its address, so check the serial.

    This happens during the handshake, before the access code is sent.
    """
    serial = None

    def wrap_socket(self, sock, server_hostname=None, **options):
        return super().wrap_socket(sock, server_hostname=self.serial, **options)


def printer_context(serial, ca_file):
    context = PrinterContext(ssl.PROTOCOL_TLS_CLIENT)
    context.serial = serial
    context.load_verify_locations(ca_file)
    return context


def status() -> dict:
    path = Path.home() / ".config/bambu-mcp/printer.json"
    if not path.is_file():
        raise RuntimeError(f"Set up LAN monitoring in {path} first.")
    if path.stat().st_mode & 0o077:
        raise RuntimeError(f"Run chmod 600 on {path}.")
    config = json.loads(path.read_text())
    done, report, errors = Event(), {}, []
    topic = f"device/{config['serial']}"

    def connected(client, userdata, flags, reason, properties):
        if reason.is_failure:
            errors.append(str(reason))
            done.set()
        else:
            client.subscribe(f"{topic}/report")

    def subscribed(client, userdata, mid, reasons, properties):
        if any(reason.is_failure for reason in reasons):
            errors.append("Printer refused the report subscription.")
            done.set()
        else:
            client.publish(f"{topic}/request", json.dumps(
                {"pushing": {"sequence_id": "0", "command": "pushall", "version": 1, "push_target": 1}}))

    def received(client, userdata, message):
        try:
            data = json.loads(message.payload).get("print", {})
        except (ValueError, AttributeError):
            return
        if isinstance(data, dict) and "gcode_state" in data and "nozzle_temper" in data:
            report.update(data)
            done.set()

    client = Client(CallbackAPIVersion.VERSION2)
    client.username_pw_set("bblp", config["access_code"])
    client.tls_set_context(printer_context(config["serial"], config["ca_file"]))
    client.on_connect, client.on_subscribe, client.on_message = connected, subscribed, received
    client.connect_timeout = 5
    client.connect(config["host"], 8883)
    client.loop_start()
    try:
        done.wait(10)
    finally:
        client.disconnect()
        client.loop_stop()
    if errors or not report:
        raise RuntimeError(errors[0] if errors else "No full printer status report received.")
    return report
