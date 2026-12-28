"""A pretend outside delivery partner. The ETL asks it to confirm deliveries.

POST /v1/confirm  {"parcels": ["PKG-00000001", ...]}  ->  {"confirmed": [...]}
GET  /health      ->  {"status": "ok"}

Like a real partner, it checks an API key and allows only so many requests a
minute. Its settings are in platform/configs/carrier_api.yaml.
"""
import json
import random
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from common import connect, log, run_forever, settings, wait_until_seeded

lock = threading.Lock()
recent = deque()                                      # when each accepted request came in
totals = {"answered": 0, "refused": 0, "ms": 0.0}     # since the last log line


def refusal(sent_key):
    """The reason to refuse this request, or None if it is fine."""
    rules = settings("carrier_api")
    if sent_key != rules["api_key"]:
        return 401, "Unauthorized", "the API key is not valid"
    now = time.monotonic()
    while recent and recent[0] < now - 60:
        recent.popleft()
    if len(recent) >= rules["rate_limit_per_minute"]:
        return 429, "Too Many Requests", f"limit is {rules['rate_limit_per_minute']} per minute"
    recent.append(now)
    return None


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply(200, {"status": "ok"}) if self.path == "/health" \
            else self.reply(404, {"error": "Not Found"})

    def do_POST(self):
        started = time.monotonic()
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path != "/v1/confirm":
            return self.reply(404, {"error": "Not Found"})
        try:
            parcels = [str(parcel) for parcel in json.loads(body)["parcels"]]
        except (ValueError, KeyError, TypeError):
            return self.reply(400, {"error": "Bad Request"})
        with lock:
            refused = refusal(self.headers.get("X-Api-Key"))
            totals["refused"] += bool(refused)
        if refused:
            status, title, reason = refused
            log("carrier_api", "WARN", f"Refused a request from etl: HTTP {status} {title}, {reason}")
            return self.reply(status, {"error": title})
        usual = settings("carrier_api")["usual_latency_ms"]
        time.sleep(usual * random.uniform(0.7, 1.4) / 1000)
        with lock:                    # counted together, so the average is always right
            totals["answered"] += 1
            totals["ms"] += (time.monotonic() - started) * 1000
        self.reply(200, {"confirmed": parcels})

    def log_message(self, *args):
        """Keep the default web server messages out of the container output."""


def main():
    connection = connect()             # only to wait, so that older log lines come first
    wait_until_seeded(connection)
    connection.close()
    server = ThreadingHTTPServer(("0.0.0.0", settings("carrier_api")["port"]), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    log("carrier_api", "INFO", "Started and ready for requests")
    while True:
        time.sleep(60)
        with lock:
            answered, refused, spent = totals["answered"], totals["refused"], totals["ms"]
            totals.update(answered=0, refused=0, ms=0.0)
        log("carrier_api", "INFO", f"Answered {answered} requests in the last minute, "
                                   f"{refused} refused, average {spent / max(1, answered):.0f} ms")


if __name__ == "__main__":
    run_forever("carrier_api", main)
