import logging
import os
import sys
import time

import paho.mqtt.client as mqtt
import pika
from sqlmodel import Session, select

from .db import Command, Device, Sample, Status, engine
from .domain import Reading, check, evaluate, ingest, simulate


def broker(role):
    c = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id="powerhub-" + role,
        clean_session=False,
    )
    c.username_pw_set(role, os.environ["MQTT_PASSWORD"])
    c.reconnect_delay_set(1, 15)
    return c


def tick(client=None):
    with Session(engine, expire_on_commit=False) as s:
        for d, st in s.exec(
            select(Device, Status).outerjoin(Status, Status.device == Device.id)
        ).all():
            now = time.time()
            if d.mode in ("offline", "pause", "stop"):
                for cmd in s.exec(
                    select(Command).where(
                        Command.device == d.id,
                        Command.version == d.version,
                        Command.ack == None,
                    )
                ):
                    cmd.ack = now
                if d.mode == "offline":
                    check(s, d, None, now, True)
                s.commit()
                continue
            if st and st.data["version"] == d.version and now - st.ts < d.interval:
                continue
            r = simulate(d, st, now)
            if client:
                if client.is_connected():
                    client.publish(
                        f"powerhub/devices/{d.id}/telemetry", r.model_dump_json(), qos=1
                    )
            else:
                ingest(s, d.id, r)


def collect(client, userdata, msg):
    try:
        r = Reading.model_validate_json(msg.payload)
        with Session(engine) as s:
            ingest(s, msg.topic.split("/")[2], r, True)
    except ValueError:
        logging.warning("invalid telemetry")
    except Exception:
        logging.exception("ingest failed")
        raise


def queue():
    conn = pika.BlockingConnection(
        pika.ConnectionParameters(
            os.getenv("MQ_HOST", "rabbit"),
            port=int(os.getenv("MQ_PORT", "5672")),
            credentials=pika.PlainCredentials("hub", os.environ["MQ_PASSWORD"]),
            blocked_connection_timeout=5,
        )
    )
    ch = conn.channel()
    ch.exchange_declare("events", "direct", durable=True)
    for q in ["alerts", "dead"]:
        ch.queue_declare(
            q,
            durable=True,
            arguments={
                "x-dead-letter-exchange": "events",
                "x-dead-letter-routing-key": "dead",
            }
            if q == "alerts"
            else None,
        )
        ch.queue_bind(q, "events", q)
    ch.confirm_delivery()
    return conn, ch


def consume(ch, method, props, body):
    try:
        with Session(engine) as s:
            row = s.get(Sample, body.decode())
            if row:
                evaluate(s, row)
    except Exception:
        logging.exception("alert failed")
        n = (props.headers or {}).get("retry", 0)
        if n >= 3:
            with Session(engine) as s:
                row = s.get(Sample, body.decode())
                if row:
                    row.checked = True
                    s.commit()
            ch.basic_nack(method.delivery_tag, requeue=False)
            return
        ch.basic_publish(
            "events",
            "alerts",
            body,
            pika.BasicProperties(delivery_mode=2, headers={"retry": n + 1}),
            mandatory=True,
        )
    ch.basic_ack(method.delivery_tag)


def sweep(ch=None):
    with Session(engine) as s:
        for d, st in s.exec(
            select(Device, Status).outerjoin(Status, Status.device == Device.id)
        ).all():
            if d.mode not in ("pause", "stop", "offline") and time.time() - (
                st.ts if st else d.created
            ) > max(8, 3 * d.interval):
                check(s, d, None, time.time(), True)
        s.commit()
        if ch:
            for sid in s.exec(
                select(Sample.id)
                .where(Sample.checked == False)
                .order_by(Sample.ts)
                .limit(500)
            ):
                ch.basic_publish(
                    "events",
                    "alerts",
                    sid,
                    pika.BasicProperties(delivery_mode=2),
                    mandatory=True,
                )


def main(role):
    if role == "worker":
        conn, ch = queue()
        ch.basic_qos(prefetch_count=10)
        ch.basic_consume("alerts", consume)
        ch.start_consuming()
        return
    client = None
    if os.getenv("TRANSPORT") == "mqtt":
        client = broker(role)
        if role == "collector":
            client.on_connect = lambda c, *_: c.subscribe(
                "powerhub/devices/+/telemetry", 1
            )
            client.on_message = collect
        client.connect(
            os.getenv("MQTT_HOST", "mosquitto"), int(os.getenv("MQTT_PORT", "1883"))
        )
        client.loop_start()
    if role == "collector":
        conn, ch = queue()
        while True:
            if not client.is_connected():
                client.loop_start()
            sweep(ch)
            conn.sleep(1)

    last = 0
    while True:
        tick(client)
        if not client and time.time() - last > 3:
            sweep()
            last = time.time()
        time.sleep(0.25)


if __name__ == "__main__":
    main(sys.argv[1])
