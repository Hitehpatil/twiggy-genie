"""Sign up, log in and profile."""
import hashlib, hmac, secrets
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base, Session, User
from .guardrails import normalize
from .service import CITIES, Refused, create_user, user_id, _hash

class Account(Base):  # separate table, so existing tables need no migration
    __tablename__ = "accounts"
    user_id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    address: Mapped[str]

def _password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{key.hex()}"

def signup(email, password, address, diet, allergens, city, budget):
    email = email.strip().lower()
    if "@" not in email or len(password) < 8:
        raise Refused("need a valid email and a password of 8+ characters")
    token = create_user(diet, allergens, city, budget)
    try:
        with Session.begin() as s:
            s.add(Account(user_id=user_id(token), email=email,
                          password_hash=_password(password), address=address))
    except IntegrityError:
        raise Refused("email already registered")
    return token

def login(email, password):
    with Session.begin() as s:
        a = s.query(Account).filter_by(email=email.strip().lower()).first()
        salt = bytes.fromhex(a.password_hash.split(":")[0]) if a else None
        if not a or not hmac.compare_digest(a.password_hash, _password(password, salt)):
            raise Refused("wrong email or password")
        token = secrets.token_urlsafe(32)
        s.get(User, a.user_id).token_hash = _hash(token)  # old token stops working
    return token

def profile(uid):
    with Session() as s:
        u, a = s.get(User, uid), s.get(Account, uid)
        return {"email": a.email if a else None, "address": a.address if a else None,
                "diet": u.diet, "allergens": u.allergens, "city": u.city, "budget": u.budget}

def update_profile(uid, address, diet, allergens, city, budget):
    if diet not in ("veg", "jain", "eggetarian", "nonveg") or city not in CITIES:
        raise Refused("unknown diet or city")
    with Session.begin() as s:
        u, a = s.get(User, uid), s.get(Account, uid)
        u.diet, u.allergens, u.city, u.budget = diet, normalize(allergens), city, budget
        u.lat, u.lng = CITIES[city]
        u.cart = {}  # the old cart may break the new rules
        if a: a.address = address
    return profile(uid)