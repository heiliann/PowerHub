import asyncio
import os
import time
import uuid
from datetime import timedelta
from typing import Literal

import jwt
from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, func, select

from .assistant import ask, provider
from .db import (
    Alert,
    Command,
    Device,
    Group,
    Log,
    Status,
    UpdatePassword,
    User,
    UserPublic,
    UserRegister,
    engine,
    owned,
)
from .domain import SPEC, cached, history, midnight, online
from .security import create_access_token, get_password_hash, verify_password

app = FastAPI(title="PowerHub")


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse(
        status_code=422, content={"detail": "参数格式错误，请检查必填项和取值范围"}
    )


def db():
    with Session(engine) as s:
        yield s


def auth(s, token):
    try:
        uid, rev = jwt.decode(
            token,
            os.environ["SECRET_KEY"],
            algorithms=["HS256"],
            options={"require": ["exp", "sub"]},
        )["sub"].split(":")
        u = s.get(User, uuid.UUID(uid))
        if u and u.is_active and str(u.revision) == rev:
            return u
    except (ValueError, jwt.InvalidTokenError, AttributeError):
        pass
    raise HTTPException(401, "登录已过期")


def user(
    s: Session = Depends(db), cred: HTTPAuthorizationCredentials = Depends(HTTPBearer())
):
    return auth(s, cred.credentials)


def save(s, u, action):
    s.add(Log(owner=u.id, action=action))
    s.commit()


@app.get("/health")
def health(s: Session = Depends(db)):
    s.exec(select(User.id).limit(1))
    return {"status": "ok"}


@app.post("/api/register", status_code=201)
def register(body: UserRegister, s: Session = Depends(db)):
    u = User(
        email=body.email.lower(),
        full_name=body.full_name,
        hashed_password=get_password_hash(body.password),
    )
    s.add(u)
    try:
        s.commit()
    except IntegrityError:
        raise HTTPException(409, "邮箱已注册")
    return {"ok": True}


@app.post("/api/login")
def login(body: UserRegister, s: Session = Depends(db)):
    u = s.exec(select(User).where(User.email == body.email.lower())).first()
    if (
        not u
        or not u.is_active
        or not verify_password(body.password, u.hashed_password)[0]
    ):
        raise HTTPException(401, "邮箱或密码错误")
    return {"token": create_access_token(f"{u.id}:{u.revision}", timedelta(hours=12))}


@app.post("/api/password")
def password(body: UpdatePassword, u: User = Depends(user), s: Session = Depends(db)):
    if not verify_password(body.current_password, u.hashed_password)[0]:
        raise HTTPException(403, "原密码错误")
    u.hashed_password = get_password_hash(body.new_password)
    u.revision += 1
    save(s, u, "password")


@app.patch("/api/profile")
def profile(name: str, u: User = Depends(user), s: Session = Depends(db)):
    if not 0 < len(name.strip()) <= 60:
        raise HTTPException(422, "昵称不合法")
    u.full_name = name.strip()
    save(s, u, "profile")


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(None, min_length=1, max_length=50)
    group: str | None = Field(None, min_length=1, max_length=32)
    mode: (
        Literal["normal", "pause", "stop", "hot", "power", "low", "bad", "offline"]
        | None
    ) = None
    charging: bool | None = None
    interval: int | None = Field(None, ge=1, le=60)


class Create(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=50)
    group: str = Field(default="我的家", min_length=1, max_length=32)
    kind: Literal["移动电源", "桌面充电器", "户外储能"] = "移动电源"
    count: int = Field(default=1, ge=1, le=100)


def group(s, u, name):
    g = s.exec(select(Group).where(Group.owner == u.id, Group.name == name)).first()
    if not g:
        g = Group(owner=u.id, name=name)
        s.add(g)
        s.flush()
    return g.id


@app.post("/api/devices", status_code=201)
def create(body: Create, u: User = Depends(user), s: Session = Depends(db)):
    gid = group(s, u, body.group)
    ids = []
    for i in range(body.count):
        kind = body.kind if body.count == 1 else list(SPEC)[i % 3]
        d = Device(
            owner=u.id,
            gid=gid,
            kind=kind,
            name=body.name if body.count == 1 else f"{body.name} {i + 1:02}",
        )
        s.add(d)
        ids.append(d.id)
    save(s, u, "add " + str(len(ids)))
    return ids


def find(s, u, did):
    d = s.get(Device, did)
    if not d or d.owner != u.id:
        raise HTTPException(404, "设备不存在")
    return d


@app.patch("/api/devices/{did}")
def edit(did: str, body: Edit, u: User = Depends(user), s: Session = Depends(db)):
    d = find(s, u, did)
    if d.kind == "桌面充电器" and (body.mode == "low" or body.charging is not None):
        raise HTTPException(422, "无电池")
    cached(d, remove=True)
    for k, v in body.model_dump(exclude_none=True).items():
        if k == "group":
            d.gid = group(s, u, v)
        else:
            setattr(d, k, v)
    d.version += 1
    s.add(
        Command(
            device=did, version=d.version, body=body.model_dump_json(exclude_none=True)
        )
    )
    save(s, u, "edit " + did)


@app.delete("/api/devices/{did}")
def delete(did: str, u: User = Depends(user), s: Session = Depends(db)):
    d = find(s, u, did)
    cached(d, remove=True)
    s.delete(d)
    save(s, u, "delete " + did)


@app.get("/api/devices/{did}")
def detail(
    did: str,
    hours: Literal["1", "24", "168", "720"] = "24",
    u: User = Depends(user),
    s: Session = Depends(db),
):
    now = time.time()
    return history(s, find(s, u, did), now - int(hours) * 3600, now)


@app.patch("/api/alerts/{aid}")
def confirm(
    aid: int, ack: bool = True, u: User = Depends(user), s: Session = Depends(db)
):
    a = s.get(Alert, aid)
    if not a:
        raise HTTPException(404)
    find(s, u, a.device)
    a.read = True
    a.confirmed = a.confirmed or ack
    save(s, u, "alert " + str(aid))


def snapshot(s, u):
    now = time.time()
    ds = []
    groups = {g.id: g.name for g in s.exec(select(Group).where(Group.owner == u.id))}
    for d in owned(s, u.id):
        st = cached(d)
        if not st:
            st = s.exec(select(Status).where(Status.device == d.id)).first()
            if st:
                cached(d, st)
        ds.append(
            dict(
                **d.model_dump(),
                model=SPEC[d.kind][0],
                group=groups[d.gid],
                online=bool(
                    st and st.data["version"] == d.version and online(d, st.ts, now)
                ),
                reading=st.data if st else None,
                since=st.since if st else None,
            )
        )
    alerts = s.exec(
        select(Alert).join(Device).where(Device.owner == u.id).order_by(Alert.ts.desc())
    ).all()
    return dict(
        user=UserPublic.model_validate(u, from_attributes=True),
        devices=ds,
        alerts=alerts,
        ai=provider(),
        transport=os.getenv("TRANSPORT", "direct"),
    )


@app.get("/api/state")
def state(u: User = Depends(user), s: Session = Depends(db)):
    return snapshot(s, u)


@app.get("/api/energy")
def energy(
    days: Literal["1", "7", "30"] = "1",
    u: User = Depends(user),
    s: Session = Depends(db),
):
    now = time.time()
    return {
        d.id: {
            k: v
            for k, v in history(
                s, d, midnight(now) - (int(days) - 1) * 86400, now, include_points=False
            ).items()
            if k != "points"
        }
        for d in owned(s, u.id)
    }


class Question(BaseModel):
    text: str = Field(min_length=1, max_length=500)


@app.post("/api/ask")
def query(body: Question, u: User = Depends(user), s: Session = Depends(db)):
    return ask(s, u, body.text)


def signal(token):
    with Session(engine) as s:
        u = auth(s, token)
        return list(
            s.exec(
                select(func.max(Status.ts), func.count(Status.id))
                .join(Device)
                .where(Device.owner == u.id)
            ).one()
        ) + [
            s.exec(select(func.max(Log.id)).where(Log.owner == u.id)).one(),
            s.exec(
                select(func.max(Alert.id), func.max(Alert.recovered))
                .join(Device)
                .where(Device.owner == u.id)
            )
            .one()
            ._asdict(),
        ]


@app.websocket("/ws")
async def socket(ws: WebSocket):
    await ws.accept()
    try:
        token = await asyncio.wait_for(ws.receive_text(), 5)
        last = None
        while True:
            val = await asyncio.to_thread(signal, token)
            await ws.send_text("sync" if val != last else "ping")
            last = val
            await asyncio.wait_for(ws.receive_text(), 10)
            await asyncio.sleep(1)
    except (WebSocketDisconnect, RuntimeError):
        pass
    except (HTTPException, TimeoutError):
        await ws.close(code=4401)
