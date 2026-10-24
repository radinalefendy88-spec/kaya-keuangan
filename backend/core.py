import os
import uuid
from pathlib import Path
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

import bcrypt  # noqa: E402
import jwt  # noqa: E402
from fastapi import Request, HTTPException, Depends  # noqa: E402
from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402
from pymongo import ReturnDocument  # noqa: E402

client = AsyncIOMotorClient(os.environ["MONGO_URL"])
db = client[os.environ["DB_NAME"]]
JWT_ALG = "HS256"

ROLES = ["admin", "akuntan", "kasir", "viewer"]
PERMS = {
    "admin": ["*"],
    "akuntan": ["gl", "cash", "payments", "sales", "purchase", "inventory", "assets", "master"],
    "kasir": ["cash", "payments"],
    "viewer": [],
}


def new_id():
    return uuid.uuid4().hex


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def r2(x):
    return round(float(x or 0), 2)


def bad(msg, code=400):
    raise HTTPException(code, msg)


def valid_date(s):
    try:
        datetime.strptime(str(s), "%Y-%m-%d")
    except ValueError:
        bad("Format tanggal tidak valid (YYYY-MM-DD)")
    return s


def add_days(date, days):
    return (datetime.strptime(date, "%Y-%m-%d") + timedelta(days=int(days or 0))).strftime("%Y-%m-%d")


def hash_password(p):
    return bcrypt.hashpw(p.encode(), bcrypt.gensalt()).decode()


def verify_password(p, h):
    return bcrypt.checkpw(p.encode(), h.encode())


def make_token(uid, kind, delta):
    payload = {"sub": uid, "type": kind, "exp": datetime.now(timezone.utc) + delta}
    return jwt.encode(payload, os.environ["JWT_SECRET"], algorithm=JWT_ALG)


def decode_token(token, kind):
    try:
        payload = jwt.decode(token, os.environ["JWT_SECRET"], algorithms=[JWT_ALG])
    except jwt.ExpiredSignatureError:
        bad("Sesi berakhir, silakan login ulang", 401)
    except jwt.InvalidTokenError:
        bad("Token tidak valid", 401)
    if payload.get("type") != kind:
        bad("Token tidak valid", 401)
    return payload


def can_write(user, module):
    p = PERMS.get(user.get("role"), [])
    return "*" in p or module in p


def ensure(user, module):
    if not can_write(user, module):
        bad("Anda tidak memiliki hak akses untuk tindakan ini", 403)


async def get_current_user(request: Request):
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        bad("Belum login", 401)
    payload = decode_token(auth[7:], "access")
    user = await db.users.find_one({"id": payload["sub"]}, {"_id": 0, "password_hash": 0})
    if not user or not user.get("active", True):
        bad("Pengguna tidak aktif", 401)
    return user


def writer(module):
    async def dep(user=Depends(get_current_user)):
        ensure(user, module)
        return user
    return dep


async def next_number(prefix, date):
    year = str(date)[:4]
    c = await db.counters.find_one_and_update(
        {"_id": f"{prefix}-{year}"}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER
    )
    return f"{prefix}/{year}/{c['seq']:04d}"
