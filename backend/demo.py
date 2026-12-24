import os

from sqlmodel import Session, select

from .api import Create, create, register
from .db import User, UserRegister, engine, owned

with Session(engine) as s:
    email = "demo@powerhub.localhost.com"
    u = s.exec(select(User).where(User.email == email)).first()
    if not u:
        register(
            UserRegister(
                email=email, password=os.environ["DEMO_PASSWORD"], full_name="演示用户"
            ),
            s,
        )
        u = s.exec(select(User).where(User.email == email)).one()
    if not owned(s, u.id):
        for name, kind in [
            ("随行电源", "移动电源"),
            ("书房充电站", "桌面充电器"),
            ("露营电站", "户外储能"),
        ]:
            create(Create(name=name, kind=kind), u, s)
