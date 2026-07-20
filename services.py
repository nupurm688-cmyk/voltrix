"""
services.py
-----------
Business logic layer. All UI code (customer.py / admin.py) should go
through these functions rather than talking to SQLAlchemy directly --
this keeps the persistence layer swappable and makes the discount /
pricing rules unit-testable in isolation.
"""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy import func

from database import get_session
from models import Category, Product, Order, OrderItem, Customer

# --------------------------------------------------------------------------
# Discount logic (bulk-quantity discounts)
# --------------------------------------------------------------------------

# Ordered high -> low so we can short-circuit on the first tier that matches.
# Modify / extend this table to change store-wide bulk discount policy.
DISCOUNT_TIERS = [
    (20, 10.0),   # 20+ items -> 10% off
    (10, 5.0),    # 10+ items -> 5% off
]


def get_discount_pct(quantity: int) -> float:
    """Return the bulk-purchase discount percentage for a given quantity."""
    for threshold, pct in DISCOUNT_TIERS:
        if quantity >= threshold:
            return pct
    return 0.0


@dataclass
class PriceBreakdown:
    quantity: int
    unit_price: float
    original_unit_price: float
    original_total: float          # unit_price * qty (before bulk discount, after item discount)
    mrp_total: float                # original_unit_price * qty (for "you saved" vs MRP)
    bulk_discount_pct: float
    bulk_discount_amount: float
    final_total: float
    total_savings: float            # vs MRP (item discount + bulk discount)


def calculate_price(unit_price: float, original_unit_price: float, quantity: int) -> PriceBreakdown:
    """Compute the full price breakdown a customer sees for a given quantity."""
    original_total = unit_price * quantity
    mrp_total = original_unit_price * quantity

    bulk_pct = get_discount_pct(quantity)
    bulk_discount_amount = original_total * bulk_pct / 100
    final_total = original_total - bulk_discount_amount

    total_savings = mrp_total - final_total

    return PriceBreakdown(
        quantity=quantity,
        unit_price=unit_price,
        original_unit_price=original_unit_price,
        original_total=original_total,
        mrp_total=mrp_total,
        bulk_discount_pct=bulk_pct,
        bulk_discount_amount=bulk_discount_amount,
        final_total=final_total,
        total_savings=total_savings,
    )


# --------------------------------------------------------------------------
# Catalog / product queries
# --------------------------------------------------------------------------

@dataclass
class ProductDTO:
    """Plain data object -- safe to use after the DB session that created it closes."""
    id: int
    name: str
    brand: str
    category_id: int
    category_name: str
    price: float
    original_price: float
    discount_pct: float
    stock: int
    in_stock: bool
    is_flash_sale: bool
    is_trending: bool
    rating: float
    image_url: str


def _to_dto(p: Product) -> ProductDTO:
    return ProductDTO(
        id=p.id, name=p.name, brand=p.brand, category_id=p.category_id,
        category_name=p.category.name if p.category else "",
        price=p.price, original_price=p.original_price, discount_pct=p.discount_pct,
        stock=p.stock, in_stock=p.in_stock, is_flash_sale=p.is_flash_sale,
        is_trending=p.is_trending, rating=p.rating, image_url=p.image_url or "",
    )


def get_categories() -> List[Category]:
    with get_session() as db:
        cats = db.query(Category).order_by(Category.name).all()
        db.expunge_all()
        return cats


def get_products(search: str = "", category_id: Optional[int] = None,
                  sort: str = "relevance") -> List[ProductDTO]:
    with get_session() as db:
        query = db.query(Product)
        if category_id:
            query = query.filter(Product.category_id == category_id)
        if search:
            like = f"%{search.strip()}%"
            query = query.filter((Product.name.ilike(like)) | (Product.brand.ilike(like)))

        if sort == "price_low":
            query = query.order_by(Product.price.asc())
        elif sort == "price_high":
            query = query.order_by(Product.price.desc())
        elif sort == "discount":
            query = query.order_by((Product.original_price - Product.price).desc())
        else:
            query = query.order_by(Product.is_trending.desc(), Product.is_flash_sale.desc(), Product.id.asc())

        products = query.all()
        return [_to_dto(p) for p in products]


def get_product(product_id: int) -> Optional[ProductDTO]:
    with get_session() as db:
        p = db.query(Product).get(product_id)
        return _to_dto(p) if p else None


def update_product(product_id: int, *, price: Optional[float] = None,
                    stock: Optional[int] = None, original_price: Optional[float] = None) -> bool:
    """Used by the Admin Dashboard's inline edit. Returns True on success."""
    with get_session() as db:
        product = db.query(Product).get(product_id)
        if not product:
            return False
        if price is not None:
            product.price = max(0.0, float(price))
        if original_price is not None:
            product.original_price = max(0.0, float(original_price))
        if stock is not None:
            product.stock = max(0, int(stock))
        return True


def get_all_products_admin() -> List[ProductDTO]:
    with get_session() as db:
        products = db.query(Product).order_by(Product.category_id, Product.name).all()
        return [_to_dto(p) for p in products]


# --------------------------------------------------------------------------
# Checkout / orders
# --------------------------------------------------------------------------

@dataclass
class BillingAddress:
    name: str
    phone: str
    address: str
    city: str
    state: str
    pincode: str


def checkout(cart: dict, customer_name: str = "Guest Customer",
             billing: Optional[BillingAddress] = None) -> Optional[int]:
    """
    cart: {product_id: quantity}
    Creates an Order + OrderItems, decrements stock, returns the new order id.
    """
    if not cart:
        return None

    with get_session() as db:
        name_for_lookup = billing.name if billing else customer_name
        customer = db.query(Customer).filter(Customer.name == name_for_lookup).first()
        if not customer:
            customer = Customer(name=name_for_lookup)
            db.add(customer)
            db.flush()

        order = Order(customer_id=customer.id, created_at=datetime.utcnow())
        if billing:
            order.billing_name = billing.name
            order.billing_phone = billing.phone
            order.billing_address = billing.address
            order.billing_city = billing.city
            order.billing_state = billing.state
            order.billing_pincode = billing.pincode
        db.add(order)
        db.flush()

        subtotal = 0.0
        total_qty = 0
        for product_id, qty in cart.items():
            product = db.query(Product).get(int(product_id))
            if not product or qty <= 0:
                continue
            qty = min(qty, product.stock) if product.stock else 0
            if qty <= 0:
                continue
            line_subtotal = product.price * qty
            subtotal += line_subtotal
            total_qty += qty
            db.add(OrderItem(order_id=order.id, product_id=product.id, quantity=qty,
                              unit_price=product.price, subtotal=line_subtotal))
            product.stock -= qty

        if subtotal == 0:
            db.delete(order)
            return None

        discount_pct = get_discount_pct(total_qty)
        discount_amount = subtotal * discount_pct / 100

        order.subtotal = subtotal
        order.discount_pct = discount_pct
        order.discount_amount = discount_amount
        order.total_amount = subtotal - discount_amount

        db.flush()
        return order.id


# --------------------------------------------------------------------------
# Admin dashboard analytics
# --------------------------------------------------------------------------

@dataclass
class DashboardStats:
    total_revenue: float
    total_orders: int
    inventory_value: float
    total_products: int
    total_customers: int


def get_dashboard_stats() -> DashboardStats:
    with get_session() as db:
        total_revenue = db.query(func.coalesce(func.sum(Order.total_amount), 0.0)).scalar()
        total_orders = db.query(func.count(Order.id)).scalar()
        inventory_value = db.query(
            func.coalesce(func.sum(Product.price * Product.stock), 0.0)
        ).scalar()
        total_products = db.query(func.count(Product.id)).scalar()
        total_customers = db.query(func.count(Customer.id)).scalar()

        return DashboardStats(
            total_revenue=total_revenue or 0.0,
            total_orders=total_orders or 0,
            inventory_value=inventory_value or 0.0,
            total_products=total_products or 0,
            total_customers=total_customers or 0,
        )


def get_revenue_over_time(days: int = 14):
    """Returns (dates: List[str], revenue: List[float]) for the last N days."""
    with get_session() as db:
        since = datetime.utcnow() - timedelta(days=days)
        rows = (
            db.query(
                func.date(Order.created_at).label("day"),
                func.sum(Order.total_amount).label("revenue"),
            )
            .filter(Order.created_at >= since)
            .group_by("day")
            .order_by("day")
            .all()
        )
        by_day = {row.day: row.revenue for row in rows}

        dates, revenue = [], []
        for i in range(days, -1, -1):
            d = (datetime.utcnow() - timedelta(days=i)).date()
            dates.append(d.strftime("%d %b"))
            revenue.append(round(by_day.get(d.isoformat(), 0.0), 2))
        return dates, revenue


def get_sales_by_category():
    """Returns (categories: List[str], totals: List[float]) sold-value by category."""
    with get_session() as db:
        rows = (
            db.query(Category.name, func.coalesce(func.sum(OrderItem.subtotal), 0.0))
            .join(Product, Product.category_id == Category.id)
            .join(OrderItem, OrderItem.product_id == Product.id)
            .group_by(Category.name)
            .order_by(func.sum(OrderItem.subtotal).desc())
            .all()
        )
        categories = [r[0] for r in rows]
        totals = [round(r[1], 2) for r in rows]
        return categories, totals


# --------------------------------------------------------------------------
# Storefront chatbot -- lightweight rule-based intent parsing (no LLM /
# API key available in this environment). Extracts an optional category,
# an optional price ceiling ("under ₹80,000"), and a gaming/trending intent
# from free-text, then returns matching in-stock products.
# --------------------------------------------------------------------------

CATEGORY_KEYWORDS = {
    "Laptops": ["laptop", "notebook"],
    "Keyboards": ["keyboard"],
    "Mouse": ["mouse", "mice"],
    "CPUs": ["cpu", "processor"],
    "Monitors": ["monitor", "display", "screen"],
    "Pendrives": ["pendrive", "pen drive", "flash drive", "usb drive"],
    "SSDs": ["ssd", "hard drive", "harddisk", "storage drive"],
    "Speakers": ["speaker"],
    "Headphones": ["headphone", "headset", "earbud", "earphone"],
    "Smartwatches": ["smartwatch", "smart watch", "watch"],
    "Software Licenses": ["software", "antivirus", "license"],
    "Accessories": ["accessory", "accessories", "cable", "stand", "hub"],
    "Graphics Cards": ["graphics card", "gpu", "graphic card"],
    "Motherboards": ["motherboard"],
    "Power Supplies": ["power supply", "psu", "smps"],
    "Webcams": ["webcam", "camera"],
}

_PRICE_PATTERN = re.compile(
    r'(?:under|below|less than|within|upto|up to|max)\s*(?:₹|rs\.?|inr)?\s*([\d,]+)\s*(k)?',
    re.IGNORECASE,
)


@dataclass
class ChatRecommendation:
    products: List[ProductDTO]
    matched_category: Optional[str]
    price_ceiling: Optional[float]


def chatbot_recommend(query: str, limit: int = 5) -> ChatRecommendation:
    """Parse a free-text shopping request and return matching product recommendations."""
    q = query.lower()

    category_id = None
    matched_category = None
    with get_session() as db:
        for cat_name, keywords in CATEGORY_KEYWORDS.items():
            if any(kw in q for kw in keywords):
                cat = db.query(Category).filter(Category.name == cat_name).first()
                if cat:
                    category_id, matched_category = cat.id, cat_name
                break

    price_ceiling = None
    m = _PRICE_PATTERN.search(q)
    if m:
        price_ceiling = float(m.group(1).replace(",", ""))
        if m.group(2):  # "k" suffix, e.g. "50k"
            price_ceiling *= 1000

    wants_gaming = "gaming" in q or "trending" in q

    products = get_products(category_id=category_id, sort="relevance")
    if price_ceiling is not None:
        products = [p for p in products if p.price <= price_ceiling]
    if wants_gaming:
        gaming_matches = [p for p in products if "gaming" in p.name.lower() or p.is_trending]
        if gaming_matches:
            products = gaming_matches
    products = [p for p in products if p.in_stock]
    products.sort(key=lambda p: (-p.rating, p.price))
    return ChatRecommendation(
        products=products[:limit],
        matched_category=matched_category,
        price_ceiling=price_ceiling,
    )
