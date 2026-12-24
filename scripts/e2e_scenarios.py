"""End-to-end scenarios of Laboratory Work 5 against a running stack, with a SIMULATED IoT client.

The client repeats the delivery rules of the ESP32 firmware (persistent queue, stable message_uid,
exponential backoff with jitter, deletion only after ACK) but is NOT the ESP32: sensors, Wi-Fi and
LittleFS are not involved. Hardware scenarios are listed separately in docs/lab5/TESTING.md.

The script creates devices, users and telemetry. Run it on a disposable stack, never on real data:

    python scripts/e2e_scenarios.py --api http://127.0.0.1:18000/api/v1 \
        --api-container iotlab5e2e-api-1 --out docs/lab5/evidence

Administrator credentials: INITIAL_ADMIN_USERNAME / INITIAL_ADMIN_PASSWORD environment variables.
Only the standard library is used.
"""

import argparse
import json
import os
import pathlib
import random
import secrets
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote


class NetworkError(Exception):
    """No HTTP answer: refused connection, timeout or broken connection."""


def request(base, method, path, body=None, token=None, timeout=10.0):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read() or b"null")
        except ValueError:
            return exc.code, None
    except (OSError, ValueError) as exc:
        raise NetworkError(str(exc)) from exc


class FaultProxy:
    """HTTP proxy between the client and the API. `faults` is consumed one item per telemetry POST."""

    def __init__(self, target):
        self.faults = []
        self.log = []
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                fault = proxy.faults.pop(0) if proxy.faults and self.path.endswith("/telemetry") else None
                proxy.log.append(fault or "ok")
                if fault == "refuse":  # the request never reaches the server
                    self.connection.close()
                    return
                if fault == "http503":
                    return self.reply(503, b'{"error":{"message":"injected"}}')
                req = urllib.request.Request(target + self.path, data=body, method="POST")
                for name in ("Content-Type", "Authorization"):
                    if self.headers.get(name):
                        req.add_header(name, self.headers[name])
                try:
                    with urllib.request.urlopen(req, timeout=10) as response:
                        status, answer = response.status, response.read()
                except urllib.error.HTTPError as exc:
                    status, answer = exc.code, exc.read()
                if fault == "timeout":  # the server has stored the message, the answer comes too late
                    time.sleep(1.5)
                    return
                self.reply(status, answer)

            def reply(self, status, body):
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


class SimulatedNode:
    """Delivery logic of the firmware with a file instead of LittleFS and shortened retry pauses."""

    BASE_DELAY = 0.1
    MAX_DELAY = 1.0

    def __init__(self, base, uid, username, password, queue_file, boot=1):
        self.base, self.uid, self.username, self.password = base, uid, username, password
        self.file, self.boot, self.sequence, self.token = queue_file, boot, 0, None
        self.queue = json.loads(queue_file.read_text()) if queue_file.exists() else []
        self.delays = []

    def _save(self):
        self.file.write_text(json.dumps(self.queue))

    def measure(self, count, start=None, step=10, temperature=None, light=None):
        start = start or datetime.now(timezone.utc) - timedelta(seconds=step * count)
        uids = []
        for i in range(count):
            self.sequence += 1
            uid = f"{self.uid}-{RUN}-{self.boot}-{self.sequence}"
            self.queue.append({
                "message_uid": uid, "device_uid": self.uid, "source": "esp32_direct",
                "temperature": round(temperature if temperature is not None else 21 + random.uniform(-1, 3), 2),
                "light_level": round(light if light is not None else 250 + random.uniform(-80, 120), 2),
                "collected_at": (start + timedelta(seconds=step * i)).isoformat(),
            })
            uids.append(uid)
        self._save()
        return uids

    def deliver_oldest(self):
        """One attempt for the oldest message: POST, then ACK, then removal from the queue."""
        message = self.queue[0]
        attempt = message.get("_attempt", 0) + 1
        try:
            if self.token is None:
                status, answer = request(self.base, "POST", "/auth/login",
                                         {"username": self.username, "password": self.password}, timeout=5)
                if status != 200:
                    raise NetworkError(f"login HTTP {status}")
                self.token = answer["access_token"]
            body = {k: v for k, v in message.items() if not k.startswith("_")}
            if attempt > 1:
                body["retry_delay_seconds"] = message["_delay"]
            status, answer = request(self.base, "POST", "/telemetry", body, self.token, timeout=1)
            if status not in (200, 201):
                raise NetworkError(f"HTTP {status}")
            status, _ = request(self.base, "POST", f"/telemetry/{answer['telemetry']['id']}/ack", {}, self.token, timeout=5)
            if status != 200:
                raise NetworkError(f"ACK HTTP {status}")
        except NetworkError as exc:
            delay = min(self.MAX_DELAY, self.BASE_DELAY * 2 ** (attempt - 1)) * random.uniform(0.8, 1.2)
            message.update(_attempt=attempt, _delay=round(delay, 3))
            self._save()
            self.delays.append(delay)
            return str(exc)
        self.queue.pop(0)
        self._save()
        return None

    def drain(self, limit=100):
        errors = []
        while self.queue and len(errors) < limit:
            error = self.deliver_oldest()
            if error:
                errors.append(error)
                time.sleep(self.delays[-1])
        return errors


RUN = secrets.token_hex(3)


class Runner:
    def __init__(self, args):
        self.args, self.base = args, args.api.rstrip("/")
        self.results = []
        self.directory = pathlib.Path(tempfile.mkdtemp(prefix="iot-e2e-"))
        self.admin = self.login(os.environ["INITIAL_ADMIN_USERNAME"], os.environ["INITIAL_ADMIN_PASSWORD"])

    def login(self, username, password):
        status, answer = request(self.base, "POST", "/auth/login", {"username": username, "password": password})
        assert status == 200, f"login of {username}: HTTP {status}"
        return answer["access_token"]

    def api(self, method, path, body=None, token=None, expect=(200, 201)):
        status, answer = request(self.base, method, path, body, token or self.admin)
        assert status in expect, f"{method} {path}: HTTP {status}, expected {expect}"
        return answer

    def node(self, suffix, base=None):
        uid = f"SIM-{suffix}-{RUN}"
        device = self.api("POST", "/devices", {"device_uid": uid, "name": f"Simulated node {suffix}"})
        password = secrets.token_urlsafe(16)
        self.api("POST", "/admin/users", {"username": uid.lower(), "email": f"{uid.lower()}@example.test",
                                          "password": password, "role": "device", "device_id": device["id"]})
        node = SimulatedNode(base or self.base, uid, uid.lower(), password, self.directory / f"{uid}.json")
        node.device_id = device["id"]
        return node

    def count(self, node, **filters):
        query = "".join(f"&{k}={quote(str(v))}" for k, v in filters.items())
        return self.api("GET", f"/telemetry?limit=1&device_id={node.device_id}{query}")["total"]

    def event(self, node, kind):
        self.api("POST", f"/devices/{node.device_id}/events",
                 {"event_type": kind, "occurred_at": datetime.now(timezone.utc).isoformat(), "description": "Simulated"})

    def scenario(self, number, name, expected, function):
        started = time.monotonic()
        try:
            actual, status = function(), "PASS"
        except (AssertionError, NetworkError, KeyError) as exc:
            actual, status = f"{type(exc).__name__}: {exc}", "FAIL"
        self.results.append({"id": number, "name": name, "expected": expected, "actual": actual,
                             "status": status, "seconds": round(time.monotonic() - started, 1)})
        print(f"[{status}] {number} {name}: {actual}")

    # ---- Scenarios ---------------------------------------------------------------------------------

    def normal(self):
        node = self.node("NORMAL")
        self.event(node, "connected")
        node.measure(20)
        errors = node.drain()
        stored = self.count(node, delivery_status="acknowledged")
        assert (errors, stored, len(node.queue)) == ([], 20, 0), (errors, stored, len(node.queue))
        return "20 of 20 messages stored and acknowledged; the local queue is empty"

    def outage_and_recovery(self):
        """Scenarios 2 and 3: the API container is really stopped and started again."""
        node = self.node("OUTAGE")
        self.event(node, "connected")
        node.measure(3)
        assert node.drain() == []
        subprocess.run(["docker", "stop", self.args.api_container], check=True, capture_output=True)
        try:
            node.token = None
            uids = node.measure(12)
            errors = [node.deliver_oldest() for _ in range(5)]
            assert all(errors) and len(node.queue) == 12, (errors, len(node.queue))
            assert all(b > a for a, b in zip(node.delays, node.delays[1:4])), node.delays
            # "Reboot": a new object reads the queue from the file, RAM state is gone.
            rebooted = SimulatedNode(node.base, node.uid, node.username, node.password, node.file, boot=2)
            rebooted.device_id = node.device_id
            assert [m["message_uid"] for m in rebooted.queue] == uids
        finally:
            subprocess.run(["docker", "start", self.args.api_container], check=True, capture_output=True)
        outage = (f"API stopped; 5 attempts failed, pauses {', '.join(f'{d:.2f}' for d in node.delays)} s; "
                  "12 messages kept, queue and UIDs unchanged after a “reboot”")
        self.results.append({"id": "2", "name": "Connection loss", "expected": "Data is buffered locally, pauses grow",
                             "actual": outage, "status": "PASS", "seconds": 0})
        print("[PASS] 2", outage)
        for _ in range(60):
            try:
                if request(self.base.removesuffix("/api/v1"), "GET", "/ready", timeout=2)[0] == 200:
                    break
            except NetworkError:
                pass
            time.sleep(0.5)
        self.event(rebooted, "disconnected")
        self.event(rebooted, "connected")
        errors = rebooted.drain()
        items = self.api("GET", f"/telemetry?limit=100&device_id={node.device_id}")["items"]
        assert {i["message_uid"] for i in items} >= set(uids) and len(items) == 15, len(items)
        assert all(i["delivery_status"] == "acknowledged" for i in items) and not rebooted.queue
        return f"After the API restart the queue was sent (repeated errors: {len(errors)}); 15 of 15 on the server, all acknowledged"

    def retransmission(self):
        proxy = FaultProxy(self.base.removesuffix("/api/v1"))
        node = self.node("RETRY", proxy.url + "/api/v1")
        node.measure(4)
        proxy.faults = ["refuse", None, "timeout", None, "http503", "http503", None, None]
        errors = node.drain()
        items = self.api("GET", f"/telemetry?limit=100&device_id={node.device_id}")["items"]
        assert len(errors) == 4 and len(items) == 4 and not node.queue, (errors, len(items))
        duplicates = 0
        for item in items:
            attempts = self.api("GET", f"/telemetry/{item['id']}/attempts")["items"]
            duplicates += sum(a["result"] == "duplicate" for a in attempts)
        assert duplicates == 1, f"duplicates {duplicates}"

        # The same message ten times in parallel, then a repeated ACK.
        body = {"message_uid": f"{node.uid}-PARALLEL", "device_uid": node.uid, "temperature": 22, "light_level": 100,
                "collected_at": datetime.now(timezone.utc).isoformat()}
        answers = []
        threads = [threading.Thread(target=lambda: answers.append(self.api("POST", "/telemetry", body))) for _ in range(10)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        created = sum(not a["is_duplicate"] for a in answers)
        assert (len(answers), created) == (10, 1), (len(answers), created)
        message_id = answers[0]["telemetry"]["id"]
        first = self.api("POST", f"/telemetry/{message_id}/ack", {})
        second = self.api("POST", f"/telemetry/{message_id}/ack", {})
        assert (first["already_acknowledged"], second["already_acknowledged"]) == (False, True)
        assert self.count(node) == 5
        return ("A dropped connection, a timeout after the write and two HTTP 503 were overcome with 4 retries; 1 duplicate recognized; "
                "10 parallel POSTs created 1 record; a repeated ACK is safe")

    def administration(self):
        password = secrets.token_urlsafe(16)
        name = f"sim-user-{RUN}"
        user = self.api("POST", "/admin/users", {"username": name, "email": f"{name}@example.test",
                                                 "password": password, "role": "viewer"})
        viewer = self.login(name, password)
        self.api("GET", "/dashboard/overview", token=viewer)
        self.api("GET", "/admin/users", token=viewer, expect=(403,))
        self.api("POST", "/devices", {"device_uid": "X-1", "name": "X-1"}, token=viewer, expect=(403,))
        self.api("PATCH", f"/admin/users/{user['id']}/role", {"role": "operator"})
        assert self.api("GET", "/auth/me", token=self.login(name, password))["role"] == "operator"
        self.api("PATCH", f"/admin/users/{user['id']}/status", {"status": "blocked", "reason": "E2E"})
        self.api("GET", "/auth/me", token=viewer, expect=(401, 403))
        settings = {s["key"]: s["value"] for s in self.api("GET", "/admin/settings")}
        key = "queue_backlog_warning_threshold"
        assert self.api("PATCH", f"/admin/settings/{key}", {"value": "60"})["value"] == "60"
        self.api("PATCH", f"/admin/settings/{key}", {"value": "not-a-number"}, expect=(400, 422))
        self.api("PATCH", f"/admin/settings/{key}", {"value": settings[key]})
        actions = self.api("GET", f"/admin/audit-logs?entity_id={user['id']}&limit=50")
        assert actions["total"] >= 3, actions["total"]
        assert password not in json.dumps(actions)
        return (f"User created, role changed, account blocked (old token rejected); "
                f"viewer gets 403; {actions['total']} audit log entries, none contains the password")

    def analytics(self):
        node = self.node("ANALYTICS")
        start = datetime.now(timezone.utc) - timedelta(minutes=5)
        for temperature, light in ((20.0, 100.0), (22.0, 300.0), (27.0, 200.0)):
            node.measure(1, start=start, temperature=temperature, light=light)
        node.drain()
        period = f"period_from={quote(start.isoformat())}&period_to={quote(datetime.now(timezone.utc).isoformat())}"
        summary = self.api("GET", f"/dashboard/timeseries?{period}&device_id={node.device_id}")["summary"]
        values = (summary["average_temperature"], summary["max_light_level"], summary["messages"])
        assert abs(values[0] - 23.0) < 0.01 and values[1:] == (300.0, 3), values
        analysis = self.api("POST", "/analytics/delay-explanations", {
            "device_id": node.device_id, "period_from": start.isoformat(), "period_to": datetime.now(timezone.utc).isoformat(),
        }, expect=(200, 201, 202, 503))
        self.api("GET", "/dashboard/overview")
        outcome = analysis.get("status") or analysis["error"]["message"]
        return (f"Average temperature 23.0 °C and maximum light level 300 lx match the manual calculation; "
                f"LLM without a provider: “{outcome}”, the rest of the system works")

    def run(self):
        self.scenario("1", "Normal delivery", "All measurements stored and acknowledged", self.normal)
        self.scenario("3", "Delivery recovery", "All buffered data delivered without loss or duplicates", self.outage_and_recovery)
        self.scenario("4", "Retransmission", "Network errors do not create duplicates", self.retransmission)
        self.scenario("5", "Administration and RBAC", "Operations completed and logged, no excess permissions", self.administration)
        self.scenario("7", "Analytics and LLM", "Aggregates are correct, a missing LLM does not affect operation", self.analytics)
        self.results.sort(key=lambda r: r["id"])
        if self.args.out:
            out = pathlib.Path(self.args.out)
            out.mkdir(parents=True, exist_ok=True)
            report = {"simulated_iot_client": True, "executed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                      "results": self.results}
            (out / "e2e_scenarios.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        failed = sum(r["status"] == "FAIL" for r in self.results)
        print(f"{len(self.results) - failed} passed, {failed} failed (simulated IoT client)")
        return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", required=True, help="API address including /api/v1")
    parser.add_argument("--api-container", required=True, help="container stopped and started in scenarios 2-3")
    parser.add_argument("--out", help="directory for e2e_scenarios.json")
    raise SystemExit(Runner(parser.parse_args()).run())
