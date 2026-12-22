from typing import TypedDict
from mcp.server.fastmcp import FastMCP, Context
from mcp.server.transport_security import TransportSecuritySettings
from . import service as svc

mcp = FastMCP("twiggy", stateless_http=True, json_response=True,
              transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

class Dish(TypedDict):
    dish_id: str; name: str; restaurant_id: str; restaurant: str; price: int
    eta_minutes: int; veg_type: str; spice_level: int; allergens: list[str]; rating: float
class Line(TypedDict):
    dish_id: str; name: str; qty: int; line_total: int
class Cart(TypedDict):
    items: list[Line]; total: int; over_budget: bool
class Preview(Cart):
    confirmation_id: str | None; message: str
class OrderStatus(TypedDict):
    order_id: int; status: str; total: int

def me(ctx: Context) -> int:
    header = ctx.request_context.request.headers.get("authorization", "")
    return svc.user_id(header.removeprefix("Bearer "))

@mcp.tool()
def search_restaurants(ctx: Context, query: str = "", cuisine: str = "", max_price: int | None = None,
                       min_rating: float = 0, max_eta: int | None = None, min_spice: int = 1,
                       veg_only: bool = False) -> list[Dish]:
    """Find safe dishes from open restaurants in the user's city."""
    return svc.search(me(ctx), query, cuisine, max_price, min_rating, max_eta, min_spice, veg_only)

@mcp.tool()
def get_menu(ctx: Context, restaurant_id: str) -> list[Dish]:
    """Menu of one restaurant, filtered for the user's diet and allergens."""
    return svc.menu(me(ctx), restaurant_id)

@mcp.tool()
def add_to_cart(ctx: Context, dish_id: str, quantity: int = 1) -> Cart:
    """Set a dish's quantity in the cart. 0 removes it."""
    return svc.set_item(me(ctx), dish_id, quantity)

@mcp.tool()
def view_cart(ctx: Context) -> Cart:
    """Show the cart."""
    return svc.view_cart(me(ctx))

@mcp.tool()
def preview_order(ctx: Context, acknowledged_total: int | None = None) -> Preview:
    """Preview the order and get a confirmation id."""
    return svc.preview(me(ctx), acknowledged_total)

@mcp.tool()
def place_order(ctx: Context, confirmation_id: str) -> OrderStatus:
    """Place the order, only after the user said yes to the preview."""
    return svc.place(me(ctx), confirmation_id)

@mcp.tool()
def track_order(ctx: Context, order_id: int) -> OrderStatus:
    """Current order status."""
    return svc.track(me(ctx), order_id)

@mcp.tool()
def cancel_order(ctx: Context, order_id: int) -> OrderStatus:
    """Cancel before preparation starts."""
    return svc.cancel(me(ctx), order_id)