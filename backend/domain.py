import json
import os
import random
import time
from datetime import datetime, timedelta, timezone

import redis
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import select

from .db import Alert, Command, Device, Sample, Status

SPEC = {
    "移动电源": ("Pocket 20", 74, 30),
    "桌面充电器": ("Desk 100", 0, 100),
    "户外储能": ("Camp 1K", 1024, 800),
}
TZ = timezone(timedelta(hours=8))
cache = (
    redis.Redis.from_url(
        os.environ["REDIS_URL"],
        socket_timeout=0.25,
        socket_connect_timeout=0.25,
        retry_on_timeout=False,
    )
    if os.getenv("REDIS_URL")
    else None
)


class Reading(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    id: str = Field(pattern="^[a-f0-9]{32}$")
    ts: float = Field(gt=0)
    version: int = Field(ge=0)
    interval: int = Field(ge=1, le=60)
    power: float = Field(ge=0, le=2000)
    input: float = Field(ge=0, le=3000)
    temp: float = Field(ge=-20, le=120)
    battery: float | None = Field(ge=0, le=100)
    voltage: float = Field(gt=0, le=250)
    current: float = Field(ge=0, le=30)
    charging: bool
    fault: bool


def online(d, t, now):
    return d.mode not in ("offline", "stop", "pause") and now - t <= max(
        3 * d.interval, 8
    )


def simulate(d, last, now):
    _, capacity, rated = SPEC[d.kind]
    old = last.data if last else {}
    dt = min(now - last.ts, 2 * d.interval) if last else d.interval
    rng = random.Random(f"{os.getenv('SEED', '42')}:{d.id}:{int(now / d.interval)}")
    p = round(
        rated
        * (
            1.2
            if d.mode == "power"
            else max(
                0.12,
                min(
                    0.83,
                    old.get("power", rated * rng.uniform(0.25, 0.65)) / rated
                    + rng.uniform(-0.04, 0.04),
                ),
            )
        ),
        2,
    )
    temp = old.get("temp", 26)
    target = 76 if d.mode == "hot" else 24 + 25 * p / rated
    temp += (target - temp) * min(1, dt / (6 if d.mode == "hot" else 25))
    b = old.get("battery", rng.randint(27, 92)) if capacity else None
    charge = d.charging and bool(capacity)
    delta = rated * 0.15 if charge else -p
    if capacity:
        if d.mode == "normal" and b == 3 and old.get("version") != d.version:
            b = 15
        b = 3 if d.mode == "low" else min(100, max(0, b + delta * dt / 36 / capacity))
        if not charge and b == 0:
            p = 0
    v = 230 if rated > 100 else 20
    import uuid

    return Reading(
        id=uuid.uuid4().hex,
        ts=now,
        interval=d.interval,
        version=d.version,
        power=p,
        input=round((p + (delta if charge and b < 100 else 0)) / 0.94, 2)
        if charge or not capacity
        else 0,
        temp=round(temp, 2),
        battery=b,
        voltage=v,
        current=round(p / v, 3),
        charging=charge,
        fault=d.mode == "bad",
    )


def key(d):
    return f"ph:{d.owner}:{d.id}:{d.version}"


def cached(d, status=None, remove=False):
    if cache is None:
        return None
    try:
        k = key(d)
        if remove:
            return cache.delete(k, k + ":beat")
        if status:
            cache.setex(k, 60, json.dumps(status.model_dump()))
            cache.setex(k + ":beat", max(8, d.interval * 3), str(status.ts))
        elif raw := cache.get(k):
            item = Status.model_validate(json.loads(raw))
            if item.device == d.id and item.data.get("version") == d.version:
                return item
    except (redis.RedisError, ValueError):
        return None


def check(s, d, r, now, offline=False):
    conditions = {"设备离线": offline}
    if r and not offline:
        conditions.update(
            {
                "温度过高": r.temp >= 55,
                "功率异常": r.power > SPEC[d.kind][2],
                "电量过低": r.battery is not None and r.battery < 10,
                "上报异常": r.fault,
            }
        )
    for a in s.exec(select(Alert).where(Alert.device == d.id, Alert.active != None)):
        if not conditions.pop(a.kind, False):
            a.active = None
            a.recovered = now
    for kind, yes in conditions.items():
        if yes:
            s.add(
                Alert(
                    device=d.id,
                    kind=kind,
                    level="严重" if kind in ("温度过高", "功率异常") else "提醒",
                    ts=now,
                    active=d.id + kind,
                )
            )


def evaluate(s, sample):
    d = s.exec(
        select(Device).where(Device.id == sample.device).with_for_update()
    ).first()
    if not d or sample.checked:
        return
    st = s.exec(select(Status).where(Status.device == d.id)).first()
    if st and st.ts == sample.ts and online(d, st.ts, time.time()):
        check(s, d, Reading(**sample.data), sample.ts)
    sample.checked = True
    s.commit()


def ingest(s, did, r, queue=False):
    d = s.exec(select(Device).where(Device.id == did).with_for_update()).first()
    if (
        not d
        or r.version != d.version
        or abs(time.time() - r.ts) > 180
        or not online(d, r.ts, r.ts)
    ):
        return False
    st = s.exec(select(Status).where(Status.device == did)).first()
    if (st and st.ts >= r.ts) or s.get(Sample, r.id):
        return False
    if (r.battery is None) != (d.kind == "桌面充电器"):
        return False
    data = r.model_dump()
    row = Sample(id=r.id, device=did, ts=r.ts, data=data, checked=not queue)
    s.add(row)
    if not st:
        st = Status(device=did, ts=r.ts, since=r.ts, data=data)
    if not online(d, st.ts, r.ts) or st.data["version"] != d.version:
        st.since = r.ts
    st.ts = r.ts
    st.data = data
    s.add(st)
    for cmd in s.exec(
        select(Command).where(
            Command.device == did, Command.version == d.version, Command.ack == None
        )
    ):
        cmd.ack = r.ts
    if not queue:
        check(s, d, r, r.ts)
    # SQLAlchemy expires ORM attributes on commit in collector sessions.
    snapshot = Status(**st.model_dump())
    s.commit()
    cached(d, snapshot)
    return True


def midnight(t):
    return (
        datetime.fromtimestamp(t, TZ)
        .replace(hour=0, minute=0, second=0, microsecond=0)
        .timestamp()
    )


def history(s, d, start, end, include_points=True):
    rows = s.exec(
        select(Sample.data)
        .where(Sample.device == d.id, Sample.ts >= start - 180, Sample.ts <= end)
        .order_by(Sample.ts)
        .execution_options(yield_per=500)
    )
    points = []
    days = {}
    prev = None
    seconds = 0
    total = 0
    peak = 0
    stride = 1
    sample_no = 0
    last = None
    for x in rows:
        if x["ts"] >= start:
            peak = max(peak, x["power"])
        if (
            prev
            and prev["version"] == x["version"]
            and x["ts"] - prev["ts"] <= max(8, 3 * prev["interval"])
        ):
            a = max(start, prev["ts"])
            b = x["ts"]
            while a < b:
                c = min(b, midnight(a) + 86400)
                slope = (x["power"] - prev["power"]) / (b - prev["ts"])
                wh = (
                    (prev["power"] + slope * ((a - prev["ts"]) + (c - a) / 2))
                    * (c - a)
                    / 3600
                )
                label = datetime.fromtimestamp(a, TZ).date().isoformat()
                days[label] = days.get(label, 0) + wh
                seconds += c - a
                total += wh
                a = c
        if include_points and x["ts"] >= start:
            last = dict(x, wh=round(total, 5))
            if sample_no % stride == 0:
                points.append(last)
            sample_no += 1
            if len(points) > 1000:
                points = points[::2]
                stride *= 2
        prev = x
    if last and points[-1] != last:
        points.append(last)
    return dict(
        wh=total,
        peak=peak,
        average=total * 3600 / seconds if seconds else None,
        seconds=seconds,
        days=days,
        points=points,
    )
