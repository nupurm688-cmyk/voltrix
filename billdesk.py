"""
billdesk.py
-----------
Simulated BillDesk payment gateway page. No live BillDesk merchant
credentials exist in this environment, so this stands in for the real
integration: an actual browser redirect (not a modal) to a separately
branded page, a payment step, then a redirect back to the storefront with
a success flag -- the same shape a real redirect-based gateway integration
takes (BillDesk, like most Indian gateways, sends the shopper's browser
away to a hosted payment page rather than using an iframe/modal).

Entry point: `build_payment_page()`, mounted at /billdesk-payment in app.py.
The pending order (cart + billing + amount) is handed off via
`app.storage.user` since this page's own in-memory state does not exist --
it's a fresh page load, not a continuation of the storefront's Python state.
"""

import asyncio

from nicegui import app, ui


def build_payment_page():
    pending = app.storage.user.get("pending_order")

    if not pending:
        with ui.column().classes("w-full items-center justify-center gap-3").style(
            "height:100vh; background:#f3f4f6; margin:0;"
        ):
            ui.icon("error_outline", color="#9ca3af").classes("text-5xl")
            ui.label("No pending payment found.").style("color:#374151;")
            ui.button("Return to Voltrix", on_click=lambda: ui.navigate.to("/")).props("unelevated")
        return

    amount = pending["amount"]

    with ui.column().classes("w-full items-center justify-center").style(
        "height:100vh; background:#f3f4f6; margin:0;"
    ):
        with ui.card().style(
            "width:400px; padding:0; overflow:hidden; background:white; color:#1a1a2e; border-radius:10px;"
        ):
            with ui.row().classes("w-full items-center gap-2").style("background:#12285e; padding:16px 22px;"):
                ui.icon("lock", color="white").classes("text-2xl")
                ui.label("BillDesk Secure Payment").classes("text-white font-bold text-lg")

            with ui.column().classes("w-full gap-1").style("padding:22px 22px 8px;"):
                ui.label("Amount Payable").classes("text-xs").style("color:#6b7280;")
                ui.label(f"₹{amount:,.0f}").classes("text-3xl font-bold").style("color:#12285e;")
                ui.label("Merchant: Voltrix Retail").classes("text-xs mt-1").style("color:#9ca3af;")

            with ui.column().classes("w-full").style("padding:8px 22px;"):
                ui.separator()
                ui.label("Select Payment Method").classes("text-xs font-semibold mt-3").style("color:#374151;")
                ui.radio(["UPI", "Credit / Debit Card", "Net Banking"], value="UPI") \
                    .props("color=primary").classes("mt-1")

            action_area = ui.column().classes("w-full items-center").style("padding:8px 22px 22px;")

            async def do_pay():
                action_area.clear()
                with action_area:
                    ui.spinner(size="lg", color="primary")
                    ui.label("Processing payment…").classes("text-sm mt-2").style("color:#374151;")
                await asyncio.sleep(1.4)

                action_area.clear()
                with action_area:
                    ui.icon("check_circle", color="#16a34a").classes("text-4xl")
                    ui.label("Payment Successful!").classes("font-bold mt-2")
                    ui.label("Redirecting back to Voltrix…").classes("text-sm").style("color:#6b7280;")
                await asyncio.sleep(1.2)
                ui.navigate.to("/?payment=success")

            with action_area:
                ui.button(f"Pay ₹{amount:,.0f}", color=None, on_click=do_pay).classes("w-full").style(
                    "background:#12285e; color:white; padding:12px; border-radius:8px; font-weight:700;"
                )
                ui.label("🔒 Secured by BillDesk").classes("text-xs mt-2").style("color:#9ca3af;")
