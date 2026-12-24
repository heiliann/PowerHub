"""Bounded loopback benchmark for the provisioned Mac stack only."""

import json
import math
import os
import secrets
import statistics
import threading
import time
import uuid
from pathlib import Path

import httpx
import paho.mqtt.client as mqtt
import psutil
from sqlmodel import Session, select

from .db import Sample, User, engine


def stats(values):
    return (
        {
            "n": len(values),
            "mean_ms": round(statistics.mean(values), 2),
            "p95_ms": round(sorted(values)[math.ceil(0.95 * len(values)) - 1], 2),
        }
        if values
        else {"n": 0}
    )


def run(n):
    ready = threading.Event()
    frames = []
    prefix = "powerbench-" + uuid.uuid4().hex
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=prefix)
    client.username_pw_set("collector", os.environ["MQTT_PASSWORD"])
    client.on_connect = lambda c, *_: c.subscribe("powerhub/devices/+/telemetry", 1)
    client.on_subscribe = lambda *_: ready.set()

    def on_message(c, userdata, msg):
        frames.append((msg.topic.split("/")[2], json.loads(msg.payload)["id"]))

    client.on_message = on_message
    client.connect("127.0.0.1", 51883)
    client.loop_start()
    user = None
    try:
        if not ready.wait(4):
            raise RuntimeError("observer not ready")
        data = {"email": prefix + "@example.com", "password": secrets.token_hex(20)}
        with (
            httpx.Client(
                base_url="http://127.0.0.1:8000/api/", timeout=5, trust_env=False
            ) as http,
            Session(engine) as s,
        ):
            http.post("register", json=data).raise_for_status()
            user = s.exec(select(User).where(User.email == data["email"])).one().id
            http.headers["Authorization"] = (
                "Bearer "
                + http.post("login", json=data).raise_for_status().json()["token"]
            )
            assert http.get("state").json()["transport"] == "mqtt"
            pids = json.loads(Path(".local/processes.json").read_text())
            procs = [
                psutil.Process(pids[k][0])
                for k in ["api", "collector", "worker", "simulator"]
            ]
            for proc in procs:
                proc.cpu_percent()
            ids = set(
                http.post("devices", json={"name": "短测", "count": n})
                .raise_for_status()
                .json()
            )
            deadline = time.monotonic() + 13
            checked = {}
            db = []
            api = []
            received = {}
            while time.monotonic() < deadline:
                t = time.perf_counter()
                rows = s.exec(
                    select(Sample.id, Sample.ts, Sample.received, Sample.checked).where(
                        Sample.device.in_(ids)
                    )
                ).all()
                db.append((time.perf_counter() - t) * 1000)
                now = time.time()
                for mid, ts, recv, done in rows:
                    received[mid] = (recv - ts) * 1000
                    if done:
                        checked.setdefault(mid, (now - ts) * 1000)
                if len(api) < 20:
                    t = time.perf_counter()
                    http.get("state").raise_for_status()
                    api.append((time.perf_counter() - t) * 1000)
                time.sleep(0.18)
            observed = [mid for did, mid in frames if did in ids]
            sent = set(observed)
            if not sent:
                raise RuntimeError("no MQTT traffic")
            return dict(
                devices=n,
                frames=len(observed),
                unique=len(sent),
                stored=len(received),
                checked=len(checked),
                unchecked_pct=round(100 * len(sent - checked.keys()) / len(sent), 2),
                ingress=stats(list(received.values())),
                worker_observed=stats(list(checked.values())),
                db=stats(db),
                http=stats(api),
                cpu_pct=round(sum(p.cpu_percent() for p in procs), 2),
                rss_mib=round(sum(p.memory_info().rss for p in procs) / 2**20, 2),
            )
    finally:
        client.disconnect()
        client.loop_stop()
        if user:
            with Session(engine) as s:
                row = s.get(User, user)
                if row and row.email == prefix + "@example.com":
                    s.delete(row)
                    s.commit()


if __name__ == "__main__":
    assert engine.url.host == "127.0.0.1" and engine.url.port == 55439
    results = [run(n) for n in [10, 50, 100]]
    Path("docs/pipeline.json").write_text(json.dumps(results, indent=2) + "\n")
