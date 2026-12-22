import json, os, pathlib
from sqlalchemy import create_engine, JSON
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

# engine = create_engine(os.getenv("DATABASE_URL", "sqlite:///twiggy.db"), pool_pre_ping=True)
url = os.getenv("DATABASE_URL", "sqlite:///twiggy.db").replace("postgresql://", "postgresql+psycopg://", 1)
engine = create_engine(url, pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)

class Base(DeclarativeBase): pass

class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]; city: Mapped[str]; cuisine: Mapped[str]; description: Mapped[str]
    lat: Mapped[float]; lng: Mapped[float]; rating: Mapped[float]
    open_hours: Mapped[str]; is_open: Mapped[bool]; price_band: Mapped[int]

class Dish(Base):
    __tablename__ = "dishes"
    id: Mapped[str] = mapped_column(primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(index=True)
    name: Mapped[str]; veg_type: Mapped[str]; jain_friendly: Mapped[bool]; spice_level: Mapped[int]
    allergens: Mapped[list] = mapped_column(JSON)
    price: Mapped[int]; prep_minutes: Mapped[int]; rating: Mapped[float]

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(unique=True)
    diet: Mapped[str]; allergens: Mapped[list] = mapped_column(JSON)
    city: Mapped[str]; budget: Mapped[int]; lat: Mapped[float]; lng: Mapped[float]
    cart: Mapped[dict] = mapped_column(JSON, default=dict)  # {dish_id: qty}

class Confirmation(Base):
    __tablename__ = "confirmations"
    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int]; cart: Mapped[dict] = mapped_column(JSON)
    expires: Mapped[float]; used: Mapped[bool] = mapped_column(default=False)

class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(index=True)
    items: Mapped[dict] = mapped_column(JSON); total: Mapped[int]; placed_at: Mapped[float]
    cancelled: Mapped[bool] = mapped_column(default=False)

def init_db():
    """Create tables and seed the catalogue once."""
    Base.metadata.create_all(engine)
    data = pathlib.Path(__file__).parent.parent / "data"
    with Session.begin() as s:
        if s.query(Dish).first(): return
        for model, name in ((Restaurant, "restaurants"), (Dish, "dishes")):
            s.add_all(model(**row) for row in json.loads((data / f"{name}.json").read_text()))