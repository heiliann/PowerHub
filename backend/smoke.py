"""Local MQTT/Redis round trip on an isolated database."""

import threading
import time
import uuid

from sqlmodel import Session, SQLModel, select

from .db import Device, Group, Sample, User, engine
from .domain import cached, simulate
from .process import broker, collect


def main():
    assert engine.dialect.name == "sqlite" and "smoke" in engine.url.database
    SQLModel.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as s:
        u = User(
            email=uuid.uuid4().hex + "@example.com",
            hashed_password="disabled",
            is_active=False,
        )
        s.add(u)
        s.flush()
        g = Group(owner=u.id, name="lab")
        s.add(g)
        s.flush()
        d = Device(owner=u.id, gid=g.id, name="smoke", kind="移动电源")
        s.add(d)
        s.commit()
        ready = threading.Event()
        received = threading.Event()
        sub = broker("collector")
        pub = broker("simulator")
        sub.on_connect = lambda c, *_: c.subscribe("powerhub/devices/+/telemetry", 1)
        sub.on_subscribe = lambda *_: ready.set()

        def handle(c, data, msg):
            collect(c, data, msg)
            received.set()

        sub.on_message = handle
        for c in (sub, pub):
            c.connect("127.0.0.1", 51883)
            c.loop_start()
        try:
            assert ready.wait(4)
            r = simulate(d, None, time.time())
            for _ in range(2):
                received.clear()
                pub.publish(
                    "powerhub/devices/" + d.id + "/telemetry",
                    r.model_dump_json(),
                    qos=1,
                ).wait_for_publish(4)
                assert received.wait(4)
            assert len(s.exec(select(Sample).where(Sample.device == d.id)).all()) == 1
            assert cached(d).data == r.model_dump(), (cached(d).data, r.model_dump())
        finally:
            for c in (sub, pub):
                c.disconnect()
                c.loop_stop()


if __name__ == "__main__":
    main()
