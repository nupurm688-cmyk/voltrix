"""
admin.py
--------
Builds the Admin Dashboard panel: animated KPI cards, revenue/category
charts, and an inline product/inventory editor.

Saving a price/stock/original-price edit calls services.update_product()
and then publishes "catalog_changed" on the event bus so the Customer
Store panel (customer.py) refreshes automatically without a page reload.

KPIs/charts also auto-refresh on a timer so the dashboard stays live even
without anyone touching Save -- e.g. if stock or orders change from
another session.

Entry point: `build(container)`.
"""

import plotly.graph_objects as go
from nicegui import ui

import services
import event_bus

ACCENT = "#0a0712"       # near-black, admin header
ADMIN_HIGHLIGHT = "#a855f7"  # neon violet, admin accent (distinct from customer sakura pink)

# Plotly defaults to its own font stack ("Open Sans", verdana, arial) which
# doesn't match Quasar's Roboto used everywhere else in the app -- charts
# would otherwise visibly stick out as "a different font". Match it exactly.
CHART_FONT = "Roboto, -apple-system, 'Helvetica Neue', Helvetica, Arial, sans-serif"

# Smoothly counts a KPI value label from its current displayed number up/down
# to the new one, rather than just snapping -- reuses the marquee/fade
# keyframes already injected globally by customer.py (shared page <head>).
KPI_ANIMATE_JS = """
<script>
function voltrixAnimateNumber(id, newValue, prefix) {
  const el = document.getElementById(id);
  if (!el) return;
  const current = parseFloat((el.textContent || '0').replace(/[^0-9.-]/g, '')) || 0;
  const target = newValue;
  const duration = 700;
  const start = performance.now();
  function frame(now) {
    const t = Math.min((now - start) / duration, 1);
    const eased = 1 - Math.pow(1 - t, 3);
    const value = current + (target - current) * eased;
    el.textContent = prefix + Math.round(value).toLocaleString('en-US');
    if (t < 1) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}
</script>
"""


def build(container):
    with container:
        ui.add_head_html(KPI_ANIMATE_JS)

        with ui.column().classes("w-full sticky top-0 z-10 pb-2").style(
            "border-bottom: 1px solid #2a2a45; background:#0d0d16;"
        ):
            with ui.row().classes("w-full items-center justify-between px-4 pt-4"):
                with ui.row().classes("items-center gap-2"):
                    ui.icon("admin_panel_settings", color=ADMIN_HIGHLIGHT).classes("text-3xl voltrix-icon-pulse")
                    ui.label("Admin Dashboard").classes("text-2xl font-bold").style(f"color:{ADMIN_HIGHLIGHT}")
                ui.button("Refresh", icon="refresh", on_click=lambda: refresh_all()) \
                    .props("outline dense")

        kpi_row = ui.row().classes("w-full px-4 pt-3 gap-3 flex-wrap")
        charts_row = ui.row().classes("w-full px-4 pt-2 gap-3 flex-wrap")
        table_section = ui.column().classes("w-full p-4 gap-2")

        # -------------------------------------------------------------
        # KPI cards -- built once, then updated (with a count-up
        # animation) in place so the animation has something to animate
        # from instead of a clear+rebuild snapping straight to the value.
        # `font-variant-numeric:tabular-nums` keeps digit width constant
        # while counting so the animation doesn't jitter/reflow.
        # -------------------------------------------------------------

        kpi_specs = [
            ("revenue", "Total Revenue", "payments", "#16a34a", "₹"),
            ("orders", "Total Orders", "receipt_long", ADMIN_HIGHLIGHT, ""),
            ("inventory", "Inventory Value", "warehouse", "#ea580c", "₹"),
            ("products", "Products", "category", "#0891b2", ""),
            ("customers", "Customers", "groups", "#be185d", ""),
        ]
        kpi_value_labels = {}

        with kpi_row:
            for key, title, icon, color, prefix in kpi_specs:
                with ui.card().classes("flex-1 voltrix-fade voltrix-fade-visible").style("min-width:160px;"):
                    with ui.row().classes("items-center gap-2"):
                        ui.icon(icon, color=color).classes("text-2xl voltrix-icon-pulse")
                        ui.label(title).classes("text-xs text-gray-500 uppercase tracking-wide")
                    kpi_value_labels[key] = ui.label("0").classes("text-xl font-bold mt-1") \
                        .style("font-variant-numeric:tabular-nums;") \
                        .props(f"id=voltrix-kpi-{key}")

        def get_kpi_values():
            stats = services.get_dashboard_stats()
            return {
                "revenue": stats.total_revenue, "orders": stats.total_orders,
                "inventory": stats.inventory_value, "products": stats.total_products,
                "customers": stats.total_customers,
            }

        def set_kpis_instant():
            """Set KPI text directly via Python. Used only for the very
            first render: ui.run_javascript() calls made before the
            client's websocket has connected are silently dropped, which
            would otherwise leave every KPI stuck at "0" on first load."""
            values = get_kpi_values()
            for key, title, icon, color, prefix in kpi_specs:
                kpi_value_labels[key].text = f"{prefix}{values[key]:,.0f}"

        def update_kpis():
            """Animated update -- safe once the client is connected
            (Refresh click, Save, catalog_changed, the auto-refresh timer
            all happen well after the initial page load)."""
            values = get_kpi_values()
            for key, title, icon, color, prefix in kpi_specs:
                ui.run_javascript(f"voltrixAnimateNumber('voltrix-kpi-{key}', {values[key]}, '{prefix}')")

        # -------------------------------------------------------------
        # Charts
        # -------------------------------------------------------------

        def render_charts():
            charts_row.clear()
            dates, revenue = services.get_revenue_over_time()
            categories, totals = services.get_sales_by_category()

            with charts_row:
                with ui.card().classes("flex-1 voltrix-fade voltrix-fade-visible").style("min-width:340px;"):
                    ui.label("Revenue (last 14 days)").classes("font-semibold mb-1")
                    fig1 = go.Figure()
                    fig1.add_trace(go.Scatter(
                        x=dates, y=revenue, mode="lines+markers",
                        line=dict(color=ADMIN_HIGHLIGHT, width=3),
                        marker=dict(color=ADMIN_HIGHLIGHT, size=6),
                        fill="tozeroy", fillcolor="rgba(168,85,247,0.15)",
                        hovertemplate="%{x}<br>₹%{y:,.0f}<extra></extra>",
                    ))
                    fig1.update_layout(
                        margin=dict(l=10, r=10, t=10, b=10), height=260,
                        xaxis=dict(showgrid=False, zeroline=False, linecolor="#2a2a45"),
                        yaxis=dict(showgrid=True, gridcolor="#2a2a45", zeroline=True,
                                    zerolinecolor="#2a2a45", zerolinewidth=1, linecolor="#2a2a45"),
                        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                        font=dict(color="#cbd5e1", family=CHART_FONT),
                        hoverlabel=dict(bgcolor="#16162e", font=dict(color="#e2e8f0", family=CHART_FONT), bordercolor="#2a2a45"),
                    )
                    ui.plotly(fig1).classes("w-full")

                with ui.card().classes("flex-1 voltrix-fade voltrix-fade-visible").style("min-width:340px;"):
                    ui.label("Sales by Category").classes("font-semibold mb-1")
                    fig2 = go.Figure()
                    if categories:
                        fig2.add_trace(go.Bar(
                            x=categories, y=totals,
                            marker=dict(color="#ff4d8d", line=dict(width=0)),
                            hovertemplate="%{x}<br>₹%{y:,.0f}<extra></extra>",
                        ))
                    fig2.update_layout(
                        margin=dict(l=10, r=10, t=10, b=60), height=260,
                        xaxis=dict(tickangle=-35, zeroline=False, linecolor="#2a2a45"),
                        yaxis=dict(gridcolor="#2a2a45", zeroline=True,
                                   zerolinecolor="#2a2a45", zerolinewidth=1, linecolor="#2a2a45"),
                        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                        font=dict(color="#cbd5e1", family=CHART_FONT),
                        hoverlabel=dict(bgcolor="#16162e", font=dict(color="#e2e8f0", family=CHART_FONT), bordercolor="#2a2a45"),
                    )
                    ui.plotly(fig2).classes("w-full")

        # -------------------------------------------------------------
        # Inventory / product management table
        # -------------------------------------------------------------

        def save_row(product_id, price_input, orig_input, stock_input):
            try:
                price_val = price_input.value
                orig_val = orig_input.value
                stock_val = stock_input.value
                if price_val is None or orig_val is None or stock_val is None:
                    ui.notify("Price, MRP, and Stock can't be empty.", type="negative", position="top")
                    return

                ok = services.update_product(
                    product_id,
                    price=float(price_val),
                    original_price=float(orig_val),
                    stock=int(stock_val),
                )
                if ok:
                    ui.notify("Product updated — customer view refreshed.", type="positive", position="top")
                    event_bus.publish("catalog_changed")
                    update_kpis()
                    render_charts()
                else:
                    ui.notify("Update failed: product not found.", type="negative", position="top")
            except (TypeError, ValueError) as exc:
                ui.notify(f"Couldn't save — check the values entered ({exc}).", type="negative", position="top")

        def render_table():
            table_section.clear()
            with table_section:
                ui.label("Product & Inventory Management").classes("text-lg font-bold")
                ui.label("Edit price, MRP, or stock and click Save. Customers see the change immediately.") \
                    .classes("text-xs text-gray-500 mb-1")

                with ui.column().classes("w-full gap-0 border rounded"):
                    with ui.row().classes("w-full px-3 py-2 font-semibold text-xs uppercase") \
                            .style("background:#16162e; color:#a3b3d6;"):
                        ui.label("Product").classes("flex-grow")
                        ui.label("Category").style("width:110px;")
                        ui.label("Price (₹)").style("width:100px;")
                        ui.label("MRP (₹)").style("width:100px;")
                        ui.label("Stock").style("width:80px;")
                        ui.label("Flags").style("width:90px;")
                        ui.label("").style("width:80px;")

                    products = services.get_all_products_admin()
                    for p in products:
                        with ui.row().classes("w-full items-center px-3 py-1.5 border-t voltrix-row"):
                            with ui.column().classes("flex-grow gap-0"):
                                ui.label(p.name).classes("text-sm font-medium")
                                ui.label(p.brand).classes("text-xs text-gray-500")
                            ui.label(p.category_name).classes("text-xs").style("width:110px;")

                            price_input = ui.number(value=p.price, min=0, format="%.0f") \
                                .props("outlined dense").style("width:100px;").mark(f"price-input-{p.id}")
                            orig_input = ui.number(value=p.original_price, min=0, format="%.0f") \
                                .props("outlined dense").style("width:100px;").mark(f"orig-input-{p.id}")
                            stock_input = ui.number(value=p.stock, min=0, format="%.0f") \
                                .props("outlined dense").style("width:80px;").mark(f"stock-input-{p.id}")

                            with ui.row().classes("gap-1").style("width:90px;"):
                                if p.is_flash_sale:
                                    ui.icon("bolt", color="#ff8a00").tooltip("Flash Sale")
                                if p.is_trending:
                                    ui.icon("trending_up", color="#a855f7").tooltip("Trending")
                                if p.stock == 0:
                                    ui.icon("error", color="#dc2626").tooltip("Out of stock")

                            ui.button(
                                "Save", icon="save", color=None,
                                on_click=lambda pid=p.id, pi=price_input, oi=orig_input, si=stock_input:
                                    save_row(pid, pi, oi, si),
                            ).props("unelevated dense").style(f"background:{ADMIN_HIGHLIGHT}; color:white;").style("width:80px;").mark(f"save-{p.id}")

        # -------------------------------------------------------------

        def refresh_all():
            update_kpis()
            render_charts()
            render_table()

        def refresh_dynamic():
            """Periodic auto-refresh: KPIs/charts only -- skips the
            inventory table so it doesn't wipe out an in-progress, unsaved
            edit an admin is mid-typing."""
            update_kpis()
            render_charts()

        def on_catalog_changed():
            update_kpis()
            render_charts()
            render_table()  # keeps Stock column in sync with customer checkouts

        event_bus.subscribe("catalog_changed", on_catalog_changed)
        ui.context.client.on_disconnect(lambda: event_bus.unsubscribe("catalog_changed", on_catalog_changed))

        # Explicitly cancelled on disconnect -- a recurring ui.timer otherwise
        # keeps firing against a torn-down client (e.g. after the BillDesk
        # redirect navigates away), logging a "parent slot deleted" error
        # every tick forever instead of just stopping.
        auto_refresh_timer = ui.timer(6.0, refresh_dynamic)
        ui.context.client.on_disconnect(auto_refresh_timer.deactivate)

        # First paint uses the instant (non-animated) KPI setter -- see
        # set_kpis_instant()'s docstring for why.
        set_kpis_instant()
        render_charts()
        render_table()
