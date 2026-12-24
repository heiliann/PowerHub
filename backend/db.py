import uuid
from datetime import UTC, datetime

from pydantic import EmailStr
from sqlmodel import Field, SQLModel


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


# Shared properties
class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on creation
class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


class UserRegister(SQLModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on update, all are optional
class UserUpdate(SQLModel):
    email: EmailStr | None = Field(default=None, max_length=255)
    is_active: bool | None = None
    is_superuser: bool | None = None
    full_name: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)


class UpdatePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


# Database model, database table inferred from class name
class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    revision: int = 0


import os
import time

from sqlalchemy import JSON, Column, Index, UniqueConstraint, event
from sqlmodel import Session, create_engine, select

engine = create_engine(
    os.getenv("DATABASE_URL", "sqlite:///power.db"), pool_pre_ping=True
)
if engine.dialect.name == "sqlite":

    @event.listens_for(engine, "connect")
    def configure(c, _):
        c.execute("pragma foreign_keys=on")
        c.execute("pragma journal_mode=WAL")


class Group(SQLModel, table=True):
    __tablename__ = "device_groups"
    __table_args__ = (UniqueConstraint("owner", "name"),)
    id: int | None = Field(default=None, primary_key=True)
    owner: uuid.UUID = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    name: str


class Device(SQLModel, table=True):
    __tablename__ = "devices"
    id: str = Field(default_factory=lambda: uuid.uuid4().hex, primary_key=True)
    owner: uuid.UUID = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    gid: int = Field(foreign_key="device_groups.id")
    name: str
    kind: str
    mode: str = "normal"
    charging: bool = True
    interval: int = 5
    created: float = Field(default_factory=time.time)
    version: int = 0


class Link(SQLModel):
    device: str = Field(foreign_key="devices.id", ondelete="CASCADE", index=True)


class Status(Link, table=True):
    __tablename__ = "device_status"
    id: int | None = Field(default=None, primary_key=True)
    __table_args__ = (UniqueConstraint("device"),)
    ts: float
    since: float
    data: dict = Field(sa_column=Column(JSON, nullable=False))


class Sample(Link, table=True):
    __tablename__ = "device_telemetry"
    __table_args__ = (Index("ix_device_ts", "device", "ts", unique=True),)
    id: str = Field(primary_key=True)
    ts: float
    data: dict = Field(sa_column=Column(JSON, nullable=False))
    received: float = Field(default_factory=time.time)
    checked: bool = False


class Alert(Link, table=True):
    __tablename__ = "alerts"
    id: int | None = Field(default=None, primary_key=True)
    kind: str
    level: str
    ts: float
    active: str | None = Field(unique=True)
    read: bool = False
    confirmed: bool = False
    recovered: float | None = None


class Command(Link, table=True):
    __tablename__ = "device_commands"
    id: int | None = Field(default=None, primary_key=True)
    body: str
    version: int
    ts: float = Field(default_factory=time.time)
    ack: float | None = None


class Log(SQLModel, table=True):
    __tablename__ = "operation_logs"
    id: int | None = Field(default=None, primary_key=True)
    owner: uuid.UUID = Field(foreign_key="user.id", ondelete="CASCADE")
    action: str
    ts: float = Field(default_factory=time.time)


class Conversation(SQLModel, table=True):
    __tablename__ = "ai_conversations"
    id: int | None = Field(default=None, primary_key=True)
    owner: uuid.UUID = Field(foreign_key="user.id", ondelete="CASCADE", index=True)


class Message(SQLModel, table=True):
    __tablename__ = "ai_messages"
    id: int | None = Field(default=None, primary_key=True)
    conversation: int = Field(foreign_key="ai_conversations.id", ondelete="CASCADE")
    role: str
    content: str
    ts: float = Field(default_factory=time.time)


def owned(s: Session, uid):
    return s.exec(
        select(Device).where(Device.owner == uid).order_by(Device.created)
    ).all()


class UserPublic(UserBase):
    id: uuid.UUID
    created_at: datetime | None = None
