"""Manage only project processes, including a provisioned local Mac stack."""

import sys, time, subprocess, os, json, socket, shlex
from pathlib import Path
import psutil

root = Path.cwd()
base = root / ".local"
base.mkdir(exist_ok=True)
registry = base / "processes.json"
pids = json.loads(registry.read_text()) if registry.exists() else {}


def save():
    registry.write_text(json.dumps(pids))


def record(name, pid):
    p = psutil.Process(int(pid))
    assert Path(p.cwd()).is_relative_to(root)
    pids[name] = [p.pid, p.create_time()]
    save()


def live(name):
    try:
        pid, created = pids[name]
        p = psutil.Process(pid)
        if p.create_time() == created and Path(p.cwd()).is_relative_to(root):
            return p
    except (KeyError, psutil.NoSuchProcess):
        pass
    return None


def wait(port):
    for _ in range(100):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(f"port {port} unavailable")


def start(name, cmd, port=None):
    if not live(name):
        with (base / (name + ".log")).open("ab") as f:
            p = subprocess.Popen(
                shlex.split(cmd),
                stdout=f,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        record(name, p.pid)
        time.sleep(0.3)
        if p.poll() is not None:
            raise RuntimeError(name + " failed, see .local logs")
    if port:
        wait(port)


def stop():
    for name in reversed(list(pids)):
        p = live(name)
        if p:
            p.terminate()
            try:
                p.wait(timeout=12)
            except psutil.TimeoutExpired:
                raise RuntimeError("still running: " + name)
        pids.pop(name)
        save()


def main():
    if sys.argv[1] == "stop":
        return stop()
    if sys.argv[1] == "record":
        for arg in sys.argv[2:]:
            record(*arg.split("="))
        return
    start("pg", "bash scripts/pg.sh", 55439)
    full = sys.argv[1] == "full"
    if full:
        start(
            "redis",
            '.local/redis-7.4.2/src/redis-server --bind 127.0.0.1 --port 56379 --save "" --dir .local',
            56379,
        )
        start("mqtt", "bash scripts/mqtt-local.sh", 51883)
        start("rabbit", "bash .local/rabbit.sh", 55672)
        os.environ.update(
            TRANSPORT="mqtt",
            MQ_HOST="127.0.0.1",
            MQ_PORT="55672",
            MQTT_HOST="127.0.0.1",
            MQTT_PORT="51883",
            REDIS_URL="redis://127.0.0.1:56379",
        )
    subprocess.run(["scripts/local", "alembic", "upgrade", "head"], check=True)
    subprocess.run(["scripts/local", "python", "-m", "backend.demo"], check=True)
    if full:
        for role in ("worker", "collector"):
            start(role, "scripts/local python -m backend.process " + role)
    start("simulator", "scripts/local python -m backend.process simulator")
    start("api", "scripts/local uvicorn backend.api:app --port 8000", 8000)
    start(
        "frontend",
        "frontend/node_modules/.bin/vite frontend --host 127.0.0.1 --strictPort",
        5173,
    )
    print("http://127.0.0.1:5173")


if __name__ == "__main__":
    main()
