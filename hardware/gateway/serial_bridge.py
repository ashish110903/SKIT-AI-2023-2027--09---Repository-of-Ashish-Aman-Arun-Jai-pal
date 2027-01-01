"""Passes LoRa frames between the USB gateway and the backend.

    pip install pyserial
    python hardware/gateway/serial_bridge.py COM5 --api http://localhost:8000/api/v1

Set the INGEST_API_KEY environment variable when the backend uses one.
"""

import argparse
import json
import logging
import os
import time
import urllib.error
import urllib.request

log = logging.getLogger("lora-bridge")


def parse_line(line: str):
    """Return the request body for an RX line, or None for anything else."""
    parts = line.strip().split(",", 3)
    if len(parts) != 4 or parts[0] != "RX":
        return None
    try:
        return {"rssi": int(parts[1]), "snr": float(parts[2]), "frame": parts[3]}
    except ValueError:
        return None


def post_json(url: str, body: dict) -> dict:
    headers = {"Content-Type": "application/json"}
    if os.environ.get("INGEST_API_KEY"):
        headers["X-API-Key"] = os.environ["INGEST_API_KEY"]
    request = urllib.request.Request(url, json.dumps(body).encode(), headers)
    with urllib.request.urlopen(request, timeout=2) as response:
        return json.load(response)


def handle_line(line: str, api: str, send=post_json):
    """Forward one line. Returns the text to write to the gateway, or None.

    Nothing is acknowledged unless the backend stored it, so the node will send again.
    """
    body = parse_line(line)
    if body is None:
        return None
    try:
        reply = send(f"{api}/sensors/lora", body)
    except urllib.error.HTTPError as error:
        log.warning("Backend refused a frame: HTTP %s", error.code)
        return None
    except (OSError, ValueError) as error:
        log.warning("Backend not reachable: %s", error)
        return None
    return f"TX,{reply['ack']}\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port")
    parser.add_argument("--api", default="http://localhost:8000/api/v1")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    import serial  # pyserial

    while True:
        try:
            with serial.Serial(args.port, 115200, timeout=1) as port:
                log.info("Connected to %s", args.port)
                while True:
                    line = port.readline().decode("ascii", "replace")
                    reply = handle_line(line, args.api.rstrip("/"))
                    if reply:
                        port.write(reply.encode("ascii"))
                    elif line.strip():
                        log.info("gateway: %s", line.strip())
        except serial.SerialException as error:
            log.warning("USB gateway lost (%s). Trying again in 5 seconds.", error)
            time.sleep(5)


if __name__ == "__main__":
    main()
