live demo- https://voltrix-3div.onrender.com/
# Voltrix — Electronics Retail Management System

A split-screen retail management system built with **Python + NiceGUI**:
a customer-facing storefront on the left, and a live admin dashboard on
the right. Admin edits (price/stock) push to the storefront instantly.

```
┌───────────────────────────────┬───────────────────────────────┐
│      CUSTOMER STORE           │       ADMIN DASHBOARD         │
│  search · categories · cards  │  KPIs · charts · inventory    │
│  (scrolls independently)      │   (scrolls independently)     │
└───────────────────────────────┴───────────────────────────────┘
```

## Project structure

```
voltrix/
├── app.py           # Entry point — page layout, split screen, run()
├── customer.py       # Customer Store UI (left panel)
├── admin.py          # Admin Dashboard UI (right panel)
├── services.py       # Business logic: pricing, discounts, analytics, checkout
├── models.py          # SQLAlchemy ORM models
├── database.py        # Engine/session + first-run demo data seeding
├── event_bus.py        # Tiny pub/sub so admin edits refresh the storefront live
├── requirements.txt
└── README.md
```

## Setup (VS Code / local machine)

1. **Create a virtual environment** (recommended):

   ```bash
   python -m venv venv
   # Windows
   venv\Scripts\activate
   # macOS / Linux
   source venv/bin/activate
   ```

2. **Install dependencies**:

   ```bash
   pip install -r requirements.txt
   ```

3. **Run the app**:

   ```bash
   python app.py
   ```

4. Open **http://localhost:8080** in your browser. NiceGUI will open it
   automatically in most setups.

A SQLite file `voltrix.db` is created automatically on first run,
pre-seeded with ~16 categories, 70-ish demo products, 5 demo customers,
and 14 days of demo order history so the dashboard charts aren't empty.

To reset all data, simply delete `voltrix.db` and restart the app.

## How the pieces fit together

- **models.py** defines `Category`, `Product`, `Customer`, `Order`,
  `OrderItem` — pure SQLAlchemy, no UI code.
- **database.py** owns the engine/session and seeds demo data. Swap
  `VOLTRIX_DB_URL` env var to point at Postgres/MySQL in production
  without touching any other file.
- **services.py** is the only layer allowed to run queries. It exposes
  plain functions (`get_products`, `update_product`, `checkout`,
  `get_dashboard_stats`, `calculate_price`, ...) that both UI modules
  call. This keeps business rules (like the bulk-discount table) in one
  place and unit-testable.
- **event_bus.py** is a minimal publish/subscribe helper. When the admin
  clicks **Save** on a product, `admin.py` calls
  `event_bus.publish("catalog_changed")`; `customer.py` is subscribed to
  that event and re-renders the product grid — so shoppers see new
  prices/stock without a page refresh.
- **customer.py** / **admin.py** are pure NiceGUI view code — they call
  into `services.py` and never touch SQLAlchemy directly.

## Discount logic

Configured in `services.py`:

```python
DISCOUNT_TIERS = [
    (20, 10.0),   # 20+ items -> 10% off
    (10, 5.0),    # 10+ items -> 5% off
]
```

`services.calculate_price()` returns the full breakdown (MRP total,
price total, bulk discount %, discount amount, final total, total
savings) — used both in the live per-product "buy more, save more"
preview and in the cart summary.

Add more tiers, or change thresholds/percentages, by editing that one
list — both the storefront preview and checkout logic pick it up
automatically.

## Scaling beyond SQLite (₹20L budget / ~1 lakh customers per day)

The codebase is intentionally layered so it can grow without a rewrite:

1. **Database**: swap SQLite for managed Postgres (e.g. a small/medium
   managed instance is well within a ₹20L annual infra budget). Only
   `database.py`'s `DATABASE_URL` needs to change — `services.py`,
   `models.py`, and the UI are database-agnostic SQLAlchemy code.
2. **App server**: NiceGUI runs on FastAPI/Uvicorn already. Deploy
   behind a load balancer with multiple Uvicorn workers
   (`uvicorn app:app... --workers N`) or containers behind an
   autoscaling group for burst traffic.
3. **Caching**: for ~1 lakh customers/day, put a Redis cache in front
   of `get_products()`/category listings (which are read-heavy) and
   invalidate on `catalog_changed` events — the same event bus hook
   used for the live UI refresh can also drive cache invalidation.
4. **Event bus → message broker**: the in-process `event_bus.py` is a
   drop-in stand-in for Redis Pub/Sub or a lightweight queue once the
   admin dashboard and storefront run as separate services/processes.
5. **Static assets / images**: move product images to a CDN (S3 +
   CloudFront or equivalent) instead of inline placeholder URLs.
6. **Observability**: add structured logging + a metrics endpoint
   (Prometheus/Grafana) around `services.py` calls to watch order
   throughput and error rates as traffic grows.

## Tech stack

- **Python 3.10+**
- **NiceGUI** — UI framework (built on FastAPI + Vue/Quasar)
- **SQLAlchemy** — ORM
- **SQLite** — development database (swap-in Postgres for production)
- **Plotly** — revenue & category charts
- **FastAPI** — underlying web server (via NiceGUI)
