"""
models.py
---------
SQLAlchemy ORM models for the Voltrix Retail Management System.

Tables:
    Category    -> product categories (Laptops, Keyboards, etc.)
    Product     -> individual SKUs sold in the store
    Order       -> a single checkout / transaction
    OrderItem   -> line items belonging to an Order
    Customer    -> lightweight customer record (for the "Customers" KPI)

Kept intentionally simple (SQLite + SQLAlchemy) for local development.
The models layer has no NiceGUI / UI code in it at all, so the same
models can later be pointed at Postgres/MySQL for production scale
without touching a single UI file.
"""

from datetime import datetime

from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Boolean,
    DateTime,
    ForeignKey,
    Text,
)
from sqlalchemy.orm import relationship, declarative_base

Base = declarative_base()


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True)
    name = Column(String(80), unique=True, nullable=False)
    icon = Column(String(40), default="devices")  # Quasar/Material icon name

    products = relationship("Product", back_populates="category", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Category {self.name}>"


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True)
    name = Column(String(150), nullable=False)
    brand = Column(String(80), nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False)

    # Pricing (stored in INR)
    price = Column(Float, nullable=False)              # current selling price
    original_price = Column(Float, nullable=False)      # MRP / strike-through price

    # Inventory
    stock = Column(Integer, default=0)

    # Merchandising flags
    is_flash_sale = Column(Boolean, default=False)
    is_trending = Column(Boolean, default=False)
    rating = Column(Float, default=4.0)

    image_url = Column(Text, nullable=True)

    category = relationship("Category", back_populates="products")
    order_items = relationship("OrderItem", back_populates="product")

    @property
    def discount_pct(self) -> float:
        """Percentage discount vs. the original / MRP price."""
        if self.original_price and self.original_price > 0:
            return round((1 - self.price / self.original_price) * 100)
        return 0

    @property
    def in_stock(self) -> bool:
        return self.stock > 0

    def __repr__(self):
        return f"<Product {self.name} ₹{self.price}>"


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    email = Column(String(120), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    orders = relationship("Order", back_populates="customer")


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    subtotal = Column(Float, default=0.0)        # sum of unit_price * qty before discount
    discount_pct = Column(Float, default=0.0)    # bulk discount % applied
    discount_amount = Column(Float, default=0.0)
    total_amount = Column(Float, default=0.0)    # subtotal - discount_amount

    # Billing address -- snapshotted per order (not on Customer) since a
    # shopper's delivery address can differ order to order.
    billing_name = Column(String(120), nullable=True)
    billing_phone = Column(String(20), nullable=True)
    billing_address = Column(String(250), nullable=True)
    billing_city = Column(String(80), nullable=True)
    billing_state = Column(String(80), nullable=True)
    billing_pincode = Column(String(12), nullable=True)

    customer = relationship("Customer", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)

    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)   # price at time of purchase
    subtotal = Column(Float, nullable=False)

    order = relationship("Order", back_populates="items")
    product = relationship("Product", back_populates="order_items")
