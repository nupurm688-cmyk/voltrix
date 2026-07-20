"""
app.py
------
Voltrix Retail Management System -- main entry point.

Run with:
    python app.py

This wires together the modular pieces:
    database.py   -> engine / session / seed data
    models.py     -> SQLAlchemy ORM models
    services.py   -> business logic (pricing, discounts, analytics)
    event_bus.py  -> pub/sub so admin edits reflect instantly on the storefront
    customer.py   -> left panel (Customer Store)
    admin.py      -> right panel (Admin Dashboard)

Layout: a single page split 50/50, each half scrolls independently
(overflow-y: auto on each column, overflow hidden on the page itself).
"""

import os

from fastapi import Request
from nicegui import app, ui

import database
import customer
import admin
import billdesk
import services
import event_bus

SPLIT_SCREEN_CSS = """
<style>
  html, body { overflow: hidden; height: 100vh; margin: 0; background: #060609; }
  .voltrix-split-container { height: 100vh; }
  .voltrix-pane { height: 100vh; overflow-y: auto; overflow-x: hidden; scroll-behavior: smooth; }
  .voltrix-pane::-webkit-scrollbar { width: 8px; }
  .voltrix-pane::-webkit-scrollbar-thumb { background: #ff4d8d; border-radius: 4px; }
  * { box-sizing: border-box; }

  /* Custom (non-Tailwind) class so it isn't shadowed by Tailwind's own
     cascade layer -- a same-named override there would lose to Tailwind's
     layered utilities regardless of !important. */
  .voltrix-row:hover { background: #1a1a2a; }

  /* ---- Look & feel polish: smoother, more tactile interactions site-wide ---- */
  button, .q-chip, .q-field__control, .q-card {
    transition: transform 0.15s ease, box-shadow 0.2s ease, filter 0.15s ease, border-color 0.2s ease;
  }
  .q-btn:not(.voltrix-icon-pulse):hover { filter: brightness(1.12); }
  .q-btn:not(.voltrix-icon-pulse):active { transform: scale(0.96); }
  .q-chip:hover { filter: brightness(1.15); cursor: pointer; }
  .q-card { box-shadow: 0 4px 18px rgba(0,0,0,0.35); border-radius: 12px; }
  .q-card:hover:not(.voltrix-tilt) { transform: translateY(-3px); box-shadow: 0 10px 28px rgba(0,0,0,0.45); }
  .q-field--focused .q-field__control { box-shadow: 0 0 0 2px rgba(255,255,255,0.18); }
  .sticky.top-0 { box-shadow: 0 6px 18px rgba(0,0,0,0.35); }
  ::selection { background: rgba(255,77,141,0.35); }
</style>
"""


@ui.page("/")
def main_page(request: Request):
    database.init_db()
    ui.dark_mode(True)
    ui.add_head_html(SPLIT_SCREEN_CSS)

    # Returning from the BillDesk redirect (see billdesk.py): the pending
    # order was stashed in app.storage.user before navigating away, since
    # this page's in-memory Python state doesn't survive a real browser
    # navigation. Finalize the order now that the shopper is back.
    if request.query_params.get("payment") == "success":
        pending = app.storage.user.pop("pending_order", None)
        if pending:
            billing = pending["billing"]
            billing_addr = services.BillingAddress(
                name=billing["name"], phone=billing["phone"], address=billing["address"],
                city=billing["city"], state=billing["state"], pincode=billing["pincode"],
            )
            order_id = services.checkout(pending["cart"], customer_name=billing_addr.name, billing=billing_addr)
            if order_id:
                ui.notify(f"Order #{order_id} placed successfully via BillDesk!", type="positive", position="top")
                event_bus.publish("catalog_changed")
            else:
                ui.notify("Payment succeeded but the order couldn't be placed — items may be out of stock.",
                          type="negative", position="top")

    with ui.row().classes("w-full no-wrap gap-0 voltrix-split-container"):
        # Left: Customer Store
        with ui.column().classes("voltrix-pane").style(
            "width:50%; background:#08080c; border-right: 2px solid #ff4d8d40;"
        ) as left_pane:
            pass

        # Right: Admin Dashboard
        with ui.column().classes("voltrix-pane").style(
            "width:50%; background:#0a0712;"
        ) as right_pane:
            pass

    customer.build(left_pane)
    admin.build(right_pane)


@ui.page("/billdesk-payment")
def billdesk_payment_page():
    billdesk.build_payment_page()


if __name__ in {"__main__", "__mp_main__"}:
    ui.run(
        title="Voltrix - Retail Management System",
        favicon="⚡",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 8080)),
        reload=False,
        # Required for app.storage.user, which carries the pending order
        # (cart + billing) across the real redirect to /billdesk-payment
        # and back -- fine for this demo; rotate/move to an env var for prod.
        storage_secret="voltrix-dev-secret",
    )
