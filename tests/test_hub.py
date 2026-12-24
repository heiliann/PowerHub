import os, secrets, tempfile, time, uuid

os.environ.update(
    SECRET_KEY=secrets.token_hex(32),
    DATABASE_URL="sqlite:///" + tempfile.mkdtemp() + "/tests.db",
    AI_ENABLED="0",
)
os.environ.pop("REDIS_URL", None)
import pytest, redis
from fastapi.testclient import TestClient
from fastapi import HTTPException
from sqlmodel import SQLModel, Session, select
from backend.api import app
from backend.db import engine, User, Device, Sample, Status, Alert
from backend import domain as m
from backend.assistant import run, TOOLS
from backend.process import consume
from unittest.mock import Mock

SQLModel.metadata.create_all(engine)
c = TestClient(app)


@pytest.fixture(scope="module")
def account():
    def new():
        data = dict(
            email=uuid.uuid4().hex + "@example.com", password=secrets.token_hex(12)
        )
        assert c.post("/api/register", json=data).status_code == 201
        return {
            "Authorization": "Bearer " + c.post("/api/login", json=data).json()["token"]
        }, data

    return new(), new()


@pytest.fixture
def dev(account):
    h, _ = account[0]
    did = c.post("/api/devices", headers=h, json={"name": "我的设备"}).json()[0]
    with Session(engine, expire_on_commit=False) as s:
        yield h, did, s, s.get(Device, did)
    c.delete("/api/devices/" + did, headers=h)


def test_duplicate_user(account):
    assert c.post("/api/register", json=account[0][1]).status_code == 409


def test_wrong_password(account):
    assert (
        c.post(
            "/api/login", json=dict(account[0][1], password=secrets.token_hex(8))
        ).status_code
        == 401
    )


def test_auth():
    assert (
        c.get("/api/state", headers={"Authorization": "Bearer invalid"}).status_code
        == 401
    )


def test_public(dev):
    h, did, *_ = dev
    body = c.get("/api/state", headers=h).json()
    assert body["devices"][0]["id"] == did and "hashed_password" not in body["user"]


def test_edit(dev):
    h, did, *_ = dev
    assert (
        c.patch(
            "/api/devices/" + did, json={"name": "新", "group": "房间"}, headers=h
        ).status_code
        == 200
    )
    d = c.get("/api/state", headers=h).json()["devices"][0]
    assert (d["name"], d["group"]) == ("新", "房间")


def test_delete(dev):
    h, did, s, d = dev
    m.ingest(s, did, m.simulate(d, None, time.time()))
    assert c.delete("/api/devices/" + did, headers=h).status_code == 200
    assert not s.exec(select(Sample).where(Sample.device == did)).all()


@pytest.mark.parametrize("method", ["GET", "PATCH", "DELETE"])
def test_isolation(dev, account, method):
    assert (
        c.request(
            method,
            "/api/devices/" + dev[1],
            headers=account[1][0],
            json={"mode": "stop"},
        ).status_code
        == 404
    )


@pytest.mark.parametrize(
    "body",
    [
        {"name": ""},
        {"name": "   "},
        {"name": "x", "count": 101},
        {"name": "x", "kind": "oven"},
        {"name": "x", "owner": "bad"},
    ],
)
def test_invalid(account, body):
    assert c.post("/api/devices", headers=account[0][0], json=body).status_code == 422


@pytest.mark.parametrize("name", TOOLS)
def test_tool_isolation(dev, account, name):
    _, did, s, d = dev
    other = s.exec(select(User).where(User.id != d.owner)).first()
    with pytest.raises(HTTPException) as e:
        run(s, other, name, {"device_id": did}, time.time())
    assert e.value.status_code == 404


def test_unsafe_tool(dev):
    with pytest.raises(ValueError):
        run(dev[2], None, "sql", {}, time.time())


def test_tool_args(dev):
    with pytest.raises(ValueError):
        run(dev[2], None, "list_devices", {"owner": "x"}, time.time())


def test_duplicate(dev):
    _, did, s, d = dev
    r = m.simulate(d, None, time.time())
    assert m.ingest(s, did, r) and not m.ingest(s, did, r)
    assert len(s.exec(select(Sample).where(Sample.device == did)).all()) == 1


@pytest.mark.parametrize(
    "field,value,kind",
    [
        ("power", 100, "功率异常"),
        ("temp", 65, "温度过高"),
        ("battery", 1, "电量过低"),
        ("fault", True, "上报异常"),
    ],
)
def test_alert(dev, field, value, kind):
    _, did, s, d = dev
    now = time.time()
    for i in range(3):
        r = m.simulate(d, None, now - 3 + i)
        if i < 2:
            setattr(r, field, value)
        m.ingest(s, did, r)
        rows = s.exec(select(Alert).where(Alert.device == did)).all()
        assert (
            len(rows) == 1
            and rows[0].kind == kind
            and bool(rows[0].recovered) == (i == 2)
        )


@pytest.mark.parametrize(
    "gap,expected", [(5, 20 * 5 / 3600), (12, 20 * 12 / 3600), (60, 0)]
)
def test_energy(dev, gap, expected):
    h, did, s, d = dev
    now = time.time()
    for t, p in [(now - gap, 10), (now, 30)]:
        r = m.simulate(d, None, t)
        r.power = p
        m.ingest(s, did, r)
    body = c.get("/api/devices/" + did + "?hours=1", headers=h).json()
    assert len(body["points"]) == 2 and body["wh"] == pytest.approx(expected)


def test_cache(dev, monkeypatch):
    _, did, s, d = dev
    mock = Mock()
    monkeypatch.setattr(m, "cache", mock)
    m.ingest(s, did, m.simulate(d, None, time.time()))
    assert mock.setex.call_count == 2
    mock.get.return_value = mock.setex.call_args_list[0].args[2]
    assert m.cached(d).device == did


def test_redis_down(dev, monkeypatch):
    h, did, s, d = dev
    m.ingest(s, did, m.simulate(d, None, time.time()))
    mock = Mock()
    mock.get.side_effect = redis.ConnectionError()
    monkeypatch.setattr(m, "cache", mock)
    assert c.get("/api/state", headers=h).json()["devices"][0]["reading"]["power"] > 0


def test_ws(dev):
    with c.websocket_connect("/ws") as ws:
        ws.send_text(dev[0]["Authorization"].split()[1])
        assert ws.receive_text() == "sync"


def test_worker(dev):
    _, did, s, d = dev
    r = m.simulate(d, None, time.time())
    r.temp = 80
    m.ingest(s, did, r, True)
    ch = Mock()
    for _ in range(2):
        consume(ch, Mock(), Mock(), r.id.encode())
    assert ch.basic_ack.call_count == 2
    assert len(s.exec(select(Alert).where(Alert.device == did)).all()) == 1


def test_discharge(dev):
    _, did, s, d = dev
    d.charging = False
    now = time.time()
    r = m.simulate(d, None, now)
    assert (
        m.simulate(
            d, Status(device=did, ts=now, since=now, data=r.model_dump()), now + 5
        ).battery
        < r.battery
    )


def test_ai(dev):
    body = c.post("/api/ask", json={"text": "我有哪些设备？"}, headers=dev[0]).json()
    assert body["mode"] == "Local Demo" and "我的设备" in body["answer"]


def test_collector_expiring_session(dev, monkeypatch):
    _, did, _, d = dev
    mock = Mock()
    monkeypatch.setattr(m, "cache", mock)
    with Session(engine) as s:
        r = m.simulate(d, None, time.time())
        assert m.ingest(s, did, r, True)
    mock.get.return_value = mock.setex.call_args_list[0].args[2]
    assert m.cached(d).data == r.model_dump()


def test_old_reading_does_not_confirm_new_command(dev):
    h, did, s, d = dev
    m.ingest(s, did, m.simulate(d, None, time.time()))
    c.patch("/api/devices/" + did, headers=h, json={"mode": "normal"})
    assert not c.get("/api/state", headers=h).json()["devices"][0]["online"]


def test_clipped_midnight(dev):
    _, did, s, d = dev
    boundary = m.midnight(time.time())
    for t, p in [(boundary - 5, 10), (boundary + 5, 30)]:
        r = m.simulate(d, None, t)
        r.power = p
        s.add(Sample(id=r.id, device=did, ts=t, data=r.model_dump()))
    s.commit()
    result = m.history(s, d, boundary - 5, boundary + 5, False)
    assert list(result["days"].values()) == pytest.approx([75 / 3600, 125 / 3600])
    assert result["points"] == []
    assert m.history(s, d, boundary, boundary + 5)["wh"] == pytest.approx(125 / 3600)
