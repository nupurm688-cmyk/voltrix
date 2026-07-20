"""
database.py
-----------
Database engine / session setup + first-run seeding.

Dev default:  SQLite file `voltrix.db` in the project root.
Production:   change DATABASE_URL to a Postgres/MySQL DSN, e.g.

    postgresql+psycopg2://user:pass@host:5432/voltrix

Nothing else in the codebase needs to change -- services.py only ever
talks to SQLAlchemy sessions, never to sqlite3 directly -- so swapping
the engine is a one-line change when the business grows past SQLite.
"""

import os
import random
import urllib.parse
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from models import Base, Category, Product, Customer, Order, OrderItem

DATABASE_URL = os.environ.get("VOLTRIX_DB_URL", "sqlite:///voltrix.db")

# check_same_thread=False is required for SQLite + NiceGUI's async/multi-worker usage.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args, echo=False)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@contextmanager
def get_session():
    """Context-managed session: `with get_session() as db: ...`"""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


# --------------------------------------------------------------------------
# Seed data
# --------------------------------------------------------------------------

CATEGORY_DEFS = [
    ("Laptops", "laptop"),
    ("Keyboards", "keyboard"),
    ("Mouse", "mouse"),
    ("CPUs", "memory"),
    ("Monitors", "desktop_windows"),
    ("Pendrives", "usb"),
    ("SSDs", "storage"),
    ("Speakers", "speaker"),
    ("Headphones", "headphones"),
    ("Smartwatches", "watch"),
    ("Software Licenses", "vpn_key"),
    ("Accessories", "cable"),
    ("Graphics Cards", "sports_esports"),
    ("Motherboards", "developer_board"),
    ("Power Supplies", "bolt"),
    ("Webcams", "videocam"),
]

BRANDS_BY_CATEGORY = {
    "Laptops": ["Dell", "HP", "Lenovo", "Asus", "Acer"],
    "Keyboards": ["Logitech", "Razer", "Redragon", "HyperX", "Corsair"],
    "Mouse": ["Logitech", "Razer", "HP", "Zebronics", "Dell"],
    "CPUs": ["Intel", "AMD"],
    "Monitors": ["Samsung", "LG", "Dell", "BenQ", "Asus"],
    "Pendrives": ["SanDisk", "Kingston", "HP", "Transcend", "WD"],
    "SSDs": ["Samsung", "WD", "Crucial", "Kingston", "Seagate"],
    "Speakers": ["JBL", "Boat", "Zebronics", "Sony", "Logitech"],
    "Headphones": ["Boat", "JBL", "Sony", "Sennheiser", "Zebronics"],
    "Smartwatches": ["Noise", "Boat", "Fire-Boltt", "Titan", "Samsung"],
    "Software Licenses": ["Microsoft", "Adobe", "Kaspersky", "McAfee", "Autodesk"],
    "Accessories": ["Amazon Basics", "Zebronics", "Portronics", "HP", "Logitech"],
    "Graphics Cards": ["NVIDIA", "AMD", "Asus", "MSI", "Gigabyte"],
    "Motherboards": ["Asus", "MSI", "Gigabyte", "ASRock"],
    "Power Supplies": ["Corsair", "Cooler Master", "Seasonic", "Antec"],
    "Webcams": ["Logitech", "Zebronics", "HP", "Portronics"],
}

NAME_SUFFIXES = {
    "Laptops": ["Ultrabook 14", "Gaming Pro 15", "Business Book 13", "Creator Edition 16"],
    "Keyboards": ["Mechanical RGB", "Wireless Compact", "Membrane Pro", "TKL Gaming"],
    "Mouse": ["Wireless Silent", "Gaming Pro", "Ergo Vertical", "RGB Gaming"],
    "CPUs": ["Core Series", "Ryzen Series", "Desktop Processor", "Performance Chip"],
    "Monitors": ["24-inch FHD", "27-inch QHD", "32-inch Curved", "Ultrawide 34-inch"],
    "Pendrives": ["32GB USB 3.0", "64GB Dual Drive", "128GB Speed Edition", "256GB Metal"],
    "SSDs": ["NVMe 512GB", "SATA 1TB", "Portable 500GB", "M.2 2TB"],
    "Speakers": ["Bluetooth Party", "Soundbar Pro", "Desktop 2.1", "Portable Mini"],
    "Headphones": ["ANC Wireless", "Over-Ear Studio", "Sports Earbuds", "Gaming Headset"],
    "Smartwatches": ["Fitness Tracker", "AMOLED Pro", "Call Edition", "Sport Series"],
    "Software Licenses": ["365 Personal (1yr)", "Creative Suite (1yr)", "Total Security (1yr)", "Design Pro (1yr)"],
    "Accessories": ["USB-C Hub", "Laptop Stand", "Cable Organizer", "Cooling Pad"],
    "Graphics Cards": ["RTX Series 8GB", "RX Series 12GB", "GTX Series 6GB", "Pro Series 16GB"],
    "Motherboards": ["ATX Gaming", "Micro-ATX Board", "Mini-ITX Board", "E-ATX Workstation"],
    "Power Supplies": ["500W Bronze", "650W Gold", "750W Modular", "1000W Platinum"],
    "Webcams": ["1080p Streaming", "4K Pro", "Conference Cam", "Ring-Light Cam"],
}

PRICE_RANGES = {
    "Laptops": (32000, 130000),
    "Keyboards": (799, 6500),
    "Mouse": (399, 4500),
    "CPUs": (9500, 45000),
    "Monitors": (7500, 42000),
    "Pendrives": (299, 1800),
    "SSDs": (2200, 14000),
    "Speakers": (1200, 15000),
    "Headphones": (899, 22000),
    "Smartwatches": (1499, 18000),
    "Software Licenses": (999, 7500),
    "Accessories": (299, 3500),
    "Graphics Cards": (18000, 120000),
    "Motherboards": (6500, 35000),
    "Power Supplies": (2800, 12000),
    "Webcams": (999, 8500),
}

CATEGORY_EMOJI = {
    "Laptops": "\U0001F4BB", "Keyboards": "⌨️", "Mouse": "\U0001F5B1️",
    "CPUs": "⚙️", "Monitors": "\U0001F5A5️", "Pendrives": "\U0001F50C",
    "SSDs": "\U0001F4BD", "Speakers": "\U0001F50A", "Headphones": "\U0001F3A7",
    "Smartwatches": "⌚", "Software Licenses": "\U0001F511",
    "Accessories": "\U0001F517", "Graphics Cards": "\U0001F3AE",
    "Motherboards": "\U0001F9E9", "Power Supplies": "\U0001F50B", "Webcams": "\U0001F4F7",
}

# Hand-drawn vector icon per category (white line art, ~140x140, centered on
# a 400x300 canvas) -- an actual product silhouette rather than a generic
# emoji glyph, so the placeholder reads as "this category" at a glance.
# All shapes are centered at (200,150); origin is translated there.
CATEGORY_ICON_SVG = {
    "Laptops": (
        '<rect x="-60" y="-40" width="120" height="72" rx="5" fill="none" stroke="white" stroke-width="5"/>'
        '<rect x="-52" y="-32" width="104" height="56" fill="white" opacity="0.15"/>'
        '<path d="M-75,32 L75,32 L88,50 L-88,50 Z" fill="white" opacity="0.9"/>'
    ),
    "Keyboards": (
        '<rect x="-70" y="-32" width="140" height="64" rx="8" fill="none" stroke="white" stroke-width="5"/>'
        + "".join(
            f'<rect x="{x}" y="{y}" width="14" height="12" rx="2" fill="white" opacity="0.85"/>'
            for y in (-18, 2, 22) for x in (-58, -38, -18, 2, 22, 42)
        )
    ),
    "Mouse": (
        '<path d="M0,-52 C34,-52 50,-18 50,15 C50,50 28,58 0,58 C-28,58 -50,50 -50,15 '
        'C-50,-18 -34,-52 0,-52 Z" fill="none" stroke="white" stroke-width="5"/>'
        '<line x1="0" y1="-52" x2="0" y2="-6" stroke="white" stroke-width="4"/>'
        '<line x1="-25" y1="-6" x2="25" y2="-6" stroke="white" stroke-width="3" opacity="0.7"/>'
    ),
    "CPUs": (
        '<rect x="-42" y="-42" width="84" height="84" fill="none" stroke="white" stroke-width="5"/>'
        '<rect x="-22" y="-22" width="44" height="44" fill="white" opacity="0.25"/>'
        + "".join(f'<line x1="{x}" y1="-52" x2="{x}" y2="-42" stroke="white" stroke-width="4"/>' for x in (-25, 0, 25))
        + "".join(f'<line x1="{x}" y1="42" x2="{x}" y2="52" stroke="white" stroke-width="4"/>' for x in (-25, 0, 25))
        + "".join(f'<line x1="-52" y1="{y}" x2="-42" y2="{y}" stroke="white" stroke-width="4"/>' for y in (-25, 0, 25))
        + "".join(f'<line x1="42" y1="{y}" x2="52" y2="{y}" stroke="white" stroke-width="4"/>' for y in (-25, 0, 25))
    ),
    "Monitors": (
        '<rect x="-68" y="-48" width="136" height="84" rx="5" fill="none" stroke="white" stroke-width="5"/>'
        '<rect x="-58" y="-38" width="116" height="64" fill="white" opacity="0.15"/>'
        '<line x1="0" y1="36" x2="0" y2="54" stroke="white" stroke-width="5"/>'
        '<line x1="-32" y1="54" x2="32" y2="54" stroke="white" stroke-width="5"/>'
    ),
    "Pendrives": (
        '<rect x="-14" y="-55" width="28" height="26" fill="white" opacity="0.9"/>'
        '<rect x="-26" y="-29" width="52" height="80" rx="10" fill="none" stroke="white" stroke-width="5"/>'
    ),
    "SSDs": (
        '<rect x="-58" y="-38" width="116" height="76" rx="8" fill="none" stroke="white" stroke-width="5"/>'
        '<circle cx="28" cy="0" r="12" fill="none" stroke="white" stroke-width="4"/>'
        '<line x1="-38" y1="-16" x2="0" y2="-16" stroke="white" stroke-width="4" opacity="0.7"/>'
        '<line x1="-38" y1="4" x2="0" y2="4" stroke="white" stroke-width="4" opacity="0.7"/>'
    ),
    "Speakers": (
        '<rect x="-36" y="-58" width="72" height="116" rx="12" fill="none" stroke="white" stroke-width="5"/>'
        '<circle cx="0" cy="-24" r="16" fill="none" stroke="white" stroke-width="4"/>'
        '<circle cx="0" cy="26" r="24" fill="none" stroke="white" stroke-width="4"/>'
        '<circle cx="0" cy="26" r="9" fill="white" opacity="0.6"/>'
    ),
    "Headphones": (
        '<path d="M-52,10 C-52,-42 52,-42 52,10" fill="none" stroke="white" stroke-width="6"/>'
        '<rect x="-65" y="6" width="26" height="48" rx="12" fill="none" stroke="white" stroke-width="5"/>'
        '<rect x="39" y="6" width="26" height="48" rx="12" fill="none" stroke="white" stroke-width="5"/>'
    ),
    "Smartwatches": (
        '<rect x="-24" y="-62" width="48" height="24" rx="4" fill="white" opacity="0.4"/>'
        '<rect x="-38" y="-36" width="76" height="76" rx="16" fill="none" stroke="white" stroke-width="5"/>'
        '<circle cx="0" cy="2" r="24" fill="none" stroke="white" stroke-width="3" opacity="0.7"/>'
        '<rect x="-24" y="38" width="48" height="24" rx="4" fill="white" opacity="0.4"/>'
    ),
    "Software Licenses": (
        '<circle cx="-25" cy="0" r="28" fill="none" stroke="white" stroke-width="5"/>'
        '<circle cx="-25" cy="0" r="9" fill="white" opacity="0.5"/>'
        '<line x1="3" y1="0" x2="58" y2="0" stroke="white" stroke-width="5"/>'
        '<line x1="36" y1="0" x2="36" y2="16" stroke="white" stroke-width="5"/>'
        '<line x1="52" y1="0" x2="52" y2="16" stroke="white" stroke-width="5"/>'
    ),
    "Accessories": (
        '<circle cx="-8" cy="-32" r="20" fill="none" stroke="white" stroke-width="5"/>'
        '<path d="M-8,-12 C-8,25 -8,25 30,55" fill="none" stroke="white" stroke-width="5"/>'
        '<rect x="22" y="47" width="26" height="18" rx="4" fill="white" opacity="0.85"/>'
    ),
    "Graphics Cards": (
        '<rect x="-68" y="-28" width="136" height="56" rx="5" fill="none" stroke="white" stroke-width="5"/>'
        '<circle cx="-28" cy="0" r="17" fill="none" stroke="white" stroke-width="4"/>'
        '<circle cx="28" cy="0" r="17" fill="none" stroke="white" stroke-width="4"/>'
        '<rect x="-68" y="28" width="30" height="14" fill="white" opacity="0.85"/>'
    ),
    "Motherboards": (
        '<rect x="-62" y="-52" width="124" height="104" rx="5" fill="none" stroke="white" stroke-width="5"/>'
        '<path d="M-62,-20 h32 M-62,10 h20 M-62,34 h44 M62,-10 h-26 M62,26 h-38 M-18,-52 v26 M22,52 v-22 M-40,-52 v14 M40,52 v-14" '
        'stroke="white" stroke-width="3" fill="none" opacity="0.8"/>'
        '<rect x="-8" y="-8" width="16" height="16" fill="white" opacity="0.5"/>'
    ),
    "Power Supplies": (
        '<rect x="-52" y="-48" width="104" height="96" rx="6" fill="none" stroke="white" stroke-width="5"/>'
        '<circle cx="0" cy="-8" r="27" fill="none" stroke="white" stroke-width="4"/>'
        '<circle cx="0" cy="-8" r="27" fill="white" opacity="0.12"/>'
    ),
    "Webcams": (
        '<circle cx="0" cy="-8" r="38" fill="none" stroke="white" stroke-width="5"/>'
        '<circle cx="0" cy="-8" r="17" fill="none" stroke="white" stroke-width="4"/>'
        '<circle cx="0" cy="-8" r="6" fill="white" opacity="0.8"/>'
        '<rect x="-16" y="36" width="32" height="10" rx="3" fill="white" opacity="0.85"/>'
    ),
}

# Anime-sunset gradient pairs (sakura pink / sunset orange / neon violet),
# cycled PER PRODUCT (not per category) so items in the same category still
# look visually distinct from each other.
IMAGE_GRADIENTS = [
    ("#ff4d8d", "#a855f7"),
    ("#ff8a00", "#ff4d8d"),
    ("#a855f7", "#00d9e0"),
    ("#ff4d8d", "#ff8a00"),
    ("#7c3aed", "#ff4d8d"),
    ("#00d9e0", "#a855f7"),
    ("#ff8a00", "#7c3aed"),
    ("#00d9e0", "#ff4d8d"),
]


def category_placeholder_svg(category_name: str, variation_index: int) -> str:
    """Self-contained SVG data URI: a hand-drawn icon of the actual product
    type (not a generic emoji) on a themed gradient, picked by
    `variation_index` so products in the same category still look visually
    distinct. No external image service involved, so it can never be slow,
    broken, or (unlike a free tag-searched photo pool) accidentally show
    content unrelated to what's being sold."""
    icon = CATEGORY_ICON_SVG.get(category_name)
    if icon is None:
        emoji = CATEGORY_EMOJI.get(category_name, "\U0001F4E6")
        icon = f'<text x="0" y="0" font-size="110" text-anchor="middle" dominant-baseline="middle">{emoji}</text>'
    c1, c2 = IMAGE_GRADIENTS[variation_index % len(IMAGE_GRADIENTS)]
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="300">'
        '<defs><linearGradient id="g" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0%" stop-color="{c1}"/>'
        f'<stop offset="100%" stop-color="{c2}"/>'
        '</linearGradient></defs>'
        '<rect width="400" height="300" fill="url(#g)"/>'
        f'<g transform="translate(200,150)">{icon}</g>'
        '</svg>'
    )
    return "data:image/svg+xml," + urllib.parse.quote(svg)


def category_placeholder_svg_by_name(category_name: str) -> str:
    """Look up category_placeholder_svg() without the caller needing to know
    the category's index -- used by customer.py as the image error-src."""
    names = [name for name, _ in CATEGORY_DEFS]
    index = names.index(category_name) if category_name in names else 0
    return category_placeholder_svg(category_name, index)


def seed_if_empty():
    """Populate the database with realistic demo data on first run only."""
    rng = random.Random(42)  # deterministic seed so demo data is stable across restarts

    with get_session() as db:
        if db.query(Category).count() > 0:
            return  # already seeded

        image_variation = 0  # running counter -> every product gets a distinct icon/gradient
        for cat_idx, (cat_name, icon) in enumerate(CATEGORY_DEFS):
            category = Category(name=cat_name, icon=icon)
            db.add(category)
            db.flush()  # get category.id

            brands = BRANDS_BY_CATEGORY[cat_name]
            suffixes = NAME_SUFFIXES[cat_name]
            lo, hi = PRICE_RANGES[cat_name]

            # 4-6 products per category
            num_products = rng.randint(4, 6)
            for i in range(num_products):
                brand = rng.choice(brands)
                suffix = suffixes[i % len(suffixes)]
                name = f"{brand} {suffix}"

                price = round(rng.uniform(lo, hi), -1)  # round to nearest 10
                markup_pct = rng.choice([0, 0, 10, 15, 20, 25, 30])  # some have no discount
                original_price = round(price / (1 - markup_pct / 100), -1) if markup_pct else price

                stock = rng.choice([0, 3, 5, 8, 12, 20, 35, 50, 75])
                is_flash_sale = markup_pct >= 20 and rng.random() < 0.6
                is_trending = rng.random() < 0.25
                rating = round(rng.uniform(3.5, 5.0), 1)

                product = Product(
                    name=name,
                    brand=brand,
                    category_id=category.id,
                    price=price,
                    original_price=original_price,
                    stock=stock,
                    is_flash_sale=is_flash_sale,
                    is_trending=is_trending,
                    rating=rating,
                    image_url=category_placeholder_svg(cat_name, image_variation),
                )
                db.add(product)
                image_variation += 1

        # A handful of demo customers
        for cust_name in ["Aarav Sharma", "Priya Singh", "Rohan Mehta", "Ishaan Gupta", "Sneha Rao"]:
            db.add(Customer(name=cust_name, email=cust_name.lower().replace(" ", ".") + "@example.com"))

        db.flush()

        # Seed a bit of order history so the dashboard charts aren't empty on first launch
        _seed_demo_orders(db, rng)


def _seed_demo_orders(db, rng):
    from datetime import datetime, timedelta

    products = db.query(Product).all()
    customers = db.query(Customer).all()
    if not products or not customers:
        return

    today = datetime.utcnow()
    for day_offset in range(13, -1, -1):  # last 14 days
        order_date = today - timedelta(days=day_offset)
        num_orders = rng.randint(3, 9)
        for _ in range(num_orders):
            customer = rng.choice(customers)
            chosen = rng.sample(products, k=rng.randint(1, 3))
            order = Order(customer_id=customer.id, created_at=order_date)
            db.add(order)
            db.flush()

            subtotal = 0.0
            for p in chosen:
                qty = rng.randint(1, 4)
                line_subtotal = p.price * qty
                subtotal += line_subtotal
                db.add(OrderItem(order_id=order.id, product_id=p.id, quantity=qty,
                                  unit_price=p.price, subtotal=line_subtotal))

            discount_pct = 10 if subtotal > 40000 else (5 if subtotal > 20000 else 0)
            discount_amount = subtotal * discount_pct / 100
            order.subtotal = subtotal
            order.discount_pct = discount_pct
            order.discount_amount = discount_amount
            order.total_amount = subtotal - discount_amount


def init_db():
    """Create tables (if needed) and seed demo data on first run."""
    Base.metadata.create_all(bind=engine)
    seed_if_empty()
