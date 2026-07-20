"""
customer.py
-----------
Builds the Customer Store panel: search, category filters, product
grid (with Flash Sale / Trending badges, discount badges, quantity
selector, add-to-cart) and a live cart summary with dynamic bulk
discount pricing.

Entry point: `build(container)` -- called once per connected client
from app.py, renders everything inside the given container element.
"""

import random
from datetime import datetime, timedelta

from nicegui import app, ui

import database
import services
import event_bus

ACCENT = "#ff4d8d"      # sakura pink -- primary brand accent
FLASH_COLOR = "#ff8a00"  # sunset orange -- flash sale (light bg -> pairs with dark text below)
TREND_COLOR = "#a855f7"  # neon violet -- trending
SUCCESS = "#00d9a3"      # neon mint -- savings/success (light bg -> pairs with dark text below)

# Static -- there's no admin-side editor for these anymore, so they're
# plain constants rather than DB-backed settings.
ANNOUNCEMENTS = [
    "🚚 Free Shipping Above ₹999",
    "⭐ 15-Day Replacement",
    "💳 No Cost EMI",
    "🎁 Buy 2 Accessories Get 1 Free",
]
SALE_DURATION = timedelta(days=5, hours=14, minutes=23)

# Keyframes can't be expressed via inline .style(), so they're injected once
# as a small stylesheet. Everything else below is built with native ui.*
# elements (not raw HTML) so it behaves like the rest of the app.
BANNER_KEYFRAMES = """
<style>
  @keyframes voltrix-marquee { from { transform:translateX(0); } to { transform:translateX(-50%); } }
  @keyframes voltrix-gradient-shift { 0%, 100% { background-position:0% 50%; } 50% { background-position:100% 50%; } }
  @keyframes voltrix-float {
    0% { transform:translateY(0) translateX(0); opacity:0; }
    10% { opacity:0.85; }
    100% { transform:translateY(-170px) translateX(var(--drift, 20px)); opacity:0; }
  }
  @keyframes voltrix-balloon-rise {
    0% { transform:translateY(0) scale(1); opacity:1; }
    75% { transform:translateY(-95px) scale(1.15); opacity:1; }
    88% { transform:translateY(-100px) scale(1.35); opacity:1; }
    89% { transform:translateY(-100px) scale(0.2); opacity:0; }
    100% { opacity:0; }
  }
  @keyframes voltrix-confetti-burst {
    0% { transform:translate(0,0) scale(1); opacity:1; }
    100% { transform:translate(var(--cx), var(--cy)) scale(0.3); opacity:0; }
  }
</style>
"""

# Cart "pop" celebration: a synthesized pop/crack sound (Web Audio API -- no
# audio file needed) plus a rising balloon + confetti burst anchored to the
# cart button. Defined once as a global JS function and invoked per add-to-cart
# via ui.run_javascript, rather than redefined on every click.
CART_CELEBRATION_JS = """
<script>
function voltrixPlayPopSound() {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    const ctx = new Ctx();
    const dur = 0.18;
    const bufferSize = Math.floor(ctx.sampleRate * dur);
    const buffer = ctx.createBuffer(1, bufferSize, ctx.sampleRate);
    const data = buffer.getChannelData(0);
    for (let i = 0; i < bufferSize; i++) {
      data[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / bufferSize, 2.5);
    }
    const noise = ctx.createBufferSource();
    noise.buffer = buffer;
    const bandpass = ctx.createBiquadFilter();
    bandpass.type = 'bandpass';
    bandpass.frequency.setValueAtTime(2200, ctx.currentTime);
    bandpass.frequency.exponentialRampToValueAtTime(250, ctx.currentTime + dur);
    bandpass.Q.value = 0.7;
    const gain = ctx.createGain();
    gain.gain.setValueAtTime(1, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + dur);
    noise.connect(bandpass);
    bandpass.connect(gain);
    gain.connect(ctx.destination);
    noise.start();
    noise.stop(ctx.currentTime + dur + 0.02);
  } catch (e) { /* Web Audio unavailable -- fail silently */ }
}

function voltrixCartCelebration() {
  voltrixPlayPopSound();

  const anchor = document.getElementById('voltrix-cart-anchor');
  const rect = anchor ? anchor.getBoundingClientRect() : {left: 60, top: 60, width: 40, height: 20};
  const originX = rect.left + rect.width / 2;
  const originY = rect.top;

  const balloon = document.createElement('div');
  balloon.textContent = '\\ud83c\\udf88';
  balloon.style.cssText = 'position:fixed; left:' + (originX - 16) + 'px; top:' + originY +
    'px; font-size:30px; z-index:99999; pointer-events:none; animation:voltrix-balloon-rise 1s ease-out forwards;';
  document.body.appendChild(balloon);
  setTimeout(() => balloon.remove(), 1100);

  const confettiColors = ['#ff4d8d', '#ff8a00', '#a855f7', '#00d9a3'];
  for (let i = 0; i < 10; i++) {
    const dot = document.createElement('div');
    const angle = (Math.PI * 2 * i) / 10;
    const dist = 40 + Math.random() * 30;
    dot.style.cssText = 'position:fixed; left:' + originX + 'px; top:' + (originY - 90) +
      'px; width:6px; height:6px; border-radius:50%; z-index:99999; pointer-events:none; ' +
      'background:' + confettiColors[i % confettiColors.length] + '; ' +
      '--cx:' + (Math.cos(angle) * dist) + 'px; --cy:' + (Math.sin(angle) * dist) + 'px; ' +
      'animation:voltrix-confetti-burst 0.6s ease-out forwards; animation-delay:0.75s;';
    document.body.appendChild(dot);
    setTimeout(() => dot.remove(), 1500);
  }
}
</script>
"""

# Visual/interaction polish: glassmorphism, image zoom, and scroll fade-in
# are pure CSS. Hover tilt, cursor glow, and hero parallax need JS since they
# track the mouse / scroll position. All scoped to the customer pane so they
# don't affect the Admin Dashboard.
EFFECTS_CSS = """
<style>
  .voltrix-glass {
    background: rgba(255,255,255,0.05) !important;
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    border: 1px solid rgba(255,255,255,0.1) !important;
  }
  .voltrix-tilt { transition: transform 0.15s ease-out, box-shadow 0.15s ease-out; will-change: transform; }
  .voltrix-tilt:hover { box-shadow: 0 12px 30px rgba(0,0,0,0.4); }
  .voltrix-zoom-wrap { overflow: hidden; }
  .voltrix-zoom-wrap img { transition: transform 0.5s ease; }
  .voltrix-tilt:hover .voltrix-zoom-wrap img { transform: scale(1.1); }
  .voltrix-fade { opacity: 0; transform: translateY(14px); transition: opacity 0.6s ease, transform 0.6s ease; }
  .voltrix-fade-visible { opacity: 1; transform: translateY(0); }
  @keyframes voltrix-icon-pulse { 0%, 100% { transform: scale(1); } 50% { transform: scale(1.18); } }
  .voltrix-icon-pulse { display: inline-block; animation: voltrix-icon-pulse 2.2s ease-in-out infinite; }
  #voltrix-cursor-glow {
    position: fixed; width: 320px; height: 320px; border-radius: 50%;
    pointer-events: none; z-index: 1; transform: translate(-50%, -50%);
    background: radial-gradient(circle, rgba(255,77,141,0.16), transparent 70%);
    display: none; transition: opacity 0.2s ease;
  }
</style>
"""

EFFECTS_JS = """
<script>
(function() {
  // ---- Soft UI click "blip" on buttons (delegated, skips the cart button
  // which already plays the richer add-to-cart celebration sound) ----
  function voltrixPlayClick() {
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      const ctx = new Ctx();
      const dur = 0.08;

      const osc = ctx.createOscillator();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(880, ctx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(660, ctx.currentTime + dur);

      const gain = ctx.createGain();
      gain.gain.setValueAtTime(0.001, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.25, ctx.currentTime + 0.008);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + dur);

      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + dur + 0.02);
    } catch (e) { /* Web Audio unavailable -- fail silently */ }
  }
  document.addEventListener('click', function(e) {
    const btn = e.target.closest('button');
    if (btn && !btn.closest('#voltrix-cart-anchor')) voltrixPlayClick();
  }, true);

  // ---- Hover tilt on product cards ----
  document.addEventListener('mousemove', function(e) {
    const card = e.target.closest('.voltrix-tilt');
    if (!card) return;
    const rect = card.getBoundingClientRect();
    const px = (e.clientX - rect.left) / rect.width - 0.5;
    const py = (e.clientY - rect.top) / rect.height - 0.5;
    card.style.transform = 'perspective(700px) rotateY(' + (px * 10) + 'deg) rotateX(' + (-py * 10) + 'deg) scale(1.02)';
  });
  document.addEventListener('mouseout', function(e) {
    const card = e.target.closest('.voltrix-tilt');
    if (card && !card.contains(e.relatedTarget)) card.style.transform = '';
  });

  // ---- Fade-in on scroll ----
  // Plain bounding-rect check on a scroll/interval tick rather than
  // IntersectionObserver -- more predictable across browser/embedding
  // contexts and just as cheap for the handful of cards on screen.
  function voltrixObserveFades() {
    const vh = window.innerHeight || document.documentElement.clientHeight;
    document.querySelectorAll('.voltrix-fade:not(.voltrix-fade-visible)').forEach(el => {
      const rect = el.getBoundingClientRect();
      if (rect.top < vh - 40 && rect.bottom > 0) {
        el.classList.add('voltrix-fade-visible');
      }
    });
  }
  window.voltrixObserveFades = voltrixObserveFades;
  setInterval(voltrixObserveFades, 400);
  document.addEventListener('scroll', voltrixObserveFades, true);

  // ---- Cursor glow + hero parallax, scoped to the customer pane ----
  function voltrixInitPaneEffects() {
    const pane = document.querySelectorAll('.voltrix-pane')[0];
    if (!pane || pane.dataset.fxInit) return;
    pane.dataset.fxInit = '1';

    const glow = document.createElement('div');
    glow.id = 'voltrix-cursor-glow';
    document.body.appendChild(glow);
    pane.addEventListener('mousemove', (e) => {
      glow.style.display = 'block';
      glow.style.left = e.clientX + 'px';
      glow.style.top = e.clientY + 'px';
    });
    pane.addEventListener('mouseleave', () => { glow.style.display = 'none'; });

    pane.addEventListener('scroll', () => {
      const banner = document.getElementById('voltrix-hero-banner');
      if (banner) {
        const offset = Math.min(pane.scrollTop, 220);
        banner.style.transform = 'translateY(' + (offset * 0.12) + 'px)';
      }
    }, {passive: true});
  }
  setTimeout(voltrixInitPaneEffects, 300);
})();
</script>
"""


def build(container):
    with container:
        ui.add_head_html(BANNER_KEYFRAMES)
        ui.add_head_html(CART_CELEBRATION_JS)
        ui.add_head_html(EFFECTS_CSS)
        ui.add_head_html(EFFECTS_JS)

        state = {
            "search": "",
            "category_id": None,
            "sort": "relevance",
            "cart": {},          # product_id -> quantity
            "wishlist": set(),   # product_id set
            "billing": {"name": "", "phone": "", "address": "", "city": "", "state": "", "pincode": ""},
        }

        # ---- Sliding announcement bar + header, pinned together at the
        # top so the banner is always visible instead of scrolling away
        # after the first pixel of scroll. -----------------------------
        sticky_top = ui.column().classes("w-full sticky top-0 z-20 gap-0").style("flex-shrink:0;")

        with sticky_top:
            with ui.row().classes("w-full overflow-hidden flex-nowrap").style(
                f"background:linear-gradient(90deg,{ACCENT},{TREND_COLOR},{FLASH_COLOR},{ACCENT}); "
                "background-size:300% 100%; animation:voltrix-gradient-shift 8s ease infinite; "
                "flex-shrink:0;"
            ):
                with ui.row().classes("flex-nowrap").style(
                    "animation:voltrix-marquee 22s linear infinite; width:max-content;"
                ):
                    for text in ANNOUNCEMENTS * 2:  # duplicated once for a seamless loop
                        ui.label(text).classes("text-white font-semibold text-xs") \
                            .style("padding:6px 36px; white-space:nowrap;")

        # ---- Header -------------------------------------------------
        with sticky_top, ui.column().classes("w-full pb-2").style(
            "border-bottom: 1px solid #2a2a45; background:#0d0d16;"
        ):
            with ui.row().classes("w-full items-center justify-between px-4 pt-4"):
                with ui.row().classes("items-center gap-2"):
                    ui.icon("bolt", color=ACCENT).classes("text-3xl voltrix-icon-pulse")
                    ui.label("Voltrix").classes("text-2xl font-bold").style(f"color:{ACCENT}")
                    ui.badge("Customer Store", color=ACCENT).classes("text-xs")
                with ui.row().classes("gap-2 items-center"):
                    wishlist_button_container = ui.row()
                    cart_button_container = ui.row()

            with ui.row().classes("w-full px-4 gap-2 items-center flex-nowrap"):
                search_input = ui.input(placeholder="Search products, brands...") \
                    .props("outlined dense clearable").classes("flex-grow") \
                    .props(f'color=primary')
                sort_select = ui.select(
                    {"relevance": "Relevance", "price_low": "Price: Low to High",
                     "price_high": "Price: High to Low", "discount": "Discount"},
                    value="relevance",
                ).props("outlined dense").classes("w-48")

            category_row = ui.row().classes("w-full px-4 gap-2 flex-nowrap overflow-x-auto pb-1")

        # ---- Promo banner: static copy, live countdown, floating particles --
        sale_end = datetime.now() + SALE_DURATION
        cd_labels = {}

        with ui.column().classes("relative w-full items-center overflow-hidden").props('id=voltrix-hero-banner').style(
            "border-radius:14px; margin:14px 16px 4px; padding:30px 20px; width:calc(100% - 32px); "
            f"background: radial-gradient(circle at 15% 20%, {ACCENT}40, transparent 55%), "
            f"radial-gradient(circle at 85% 75%, {FLASH_COLOR}35, transparent 55%), "
            "linear-gradient(135deg, #0d0d16, #150826); border:1px solid #2a2a45; flex-shrink:0;"
        ):
            # floating anime-style sparkle particles, randomized once per page load
            sparkles = ["✨", "⭐", "💫"]
            for _ in range(18):
                size = random.uniform(10, 20)
                drift = random.uniform(-30, 30)
                duration = random.uniform(4, 9)
                delay = random.uniform(0, 5)
                ui.label(random.choice(sparkles)).style(
                    f"position:absolute; left:{random.uniform(0, 100):.1f}%; bottom:-10px; "
                    f"font-size:{size:.0f}px; line-height:1; "
                    f"--drift:{drift:.1f}px; opacity:0; pointer-events:none; "
                    f"animation:voltrix-float {duration:.1f}s linear infinite; animation-delay:{delay:.1f}s;"
                )

            with ui.column().classes("items-center gap-1").style("position:relative; z-index:2;"):
                ui.label("⚡ Mega Tech Fest 2026").classes("text-white font-extrabold") \
                    .style("font-size:20px; letter-spacing:0.5px;")
                ui.label("Up to 70% OFF").style(
                    "font-size:36px; font-weight:900; margin:2px 0; "
                    f"background:linear-gradient(90deg,{ACCENT},{FLASH_COLOR},{TREND_COLOR}); "
                    "-webkit-background-clip:text; background-clip:text; color:transparent;"
                )
                ui.label("Laptops • Smartphones • Gaming Gear").style("color:#c3cbe0; font-size:14px;")
                ui.label("✅ FREE Same-Day Delivery").classes("font-bold") \
                    .style(f"color:{SUCCESS}; font-size:13px; margin-bottom:8px;")

                ui.button(
                    "Shop Now", color=None,
                    on_click=lambda: ui.run_javascript(
                        "document.getElementById('voltrix-product-grid')"
                        "?.scrollIntoView({behavior:'smooth'});"
                    ),
                ).props("unelevated").style(
                    f"background:linear-gradient(90deg,{ACCENT},{FLASH_COLOR}); color:white; "
                    "padding:10px 30px; border-radius:8px; font-weight:700; "
                    f"box-shadow:0 4px 22px {ACCENT}66;"
                )

                with ui.row().classes("gap-2 mt-4"):
                    for unit in ("Days", "Hrs", "Min", "Sec"):
                        with ui.column().classes("items-center gap-0").style(
                            "background:#ffffff12; border:1px solid #2a2a45; border-radius:8px; "
                            "padding:8px 12px; min-width:54px;"
                        ):
                            cd_labels[unit] = ui.label("00").classes("font-extrabold text-white") \
                                .style("font-size:19px; font-variant-numeric:tabular-nums;")
                            ui.label(unit).style(
                                "font-size:9px; color:#a3b3d6; text-transform:uppercase; letter-spacing:0.5px;"
                            )

        def update_countdown():
            remaining = sale_end - datetime.now()
            total_seconds = max(0, int(remaining.total_seconds()))
            days, rem = divmod(total_seconds, 86400)
            hours, rem = divmod(rem, 3600)
            minutes, seconds = divmod(rem, 60)
            cd_labels["Days"].text = f"{days:02d}"
            cd_labels["Hrs"].text = f"{hours:02d}"
            cd_labels["Min"].text = f"{minutes:02d}"
            cd_labels["Sec"].text = f"{seconds:02d}"

        update_countdown()
        ui.timer(1.0, update_countdown)

        product_grid = ui.column().classes("w-full p-4 gap-3").props('id=voltrix-product-grid')

        # ---- Cart / wishlist drawers -----------------------------------
        cart_dialog = ui.dialog()
        wishlist_dialog = ui.dialog()

        # ---------------------------------------------------------------
        # Rendering helpers
        # ---------------------------------------------------------------

        def render_categories():
            category_row.clear()
            with category_row:
                chip_all = ui.chip(
                    "All", selectable=True, selected=state["category_id"] is None,
                    color=ACCENT if state["category_id"] is None else None,
                ).on("click", lambda: select_category(None))
                for cat in services.get_categories():
                    is_selected = state["category_id"] == cat.id
                    ui.chip(
                        cat.name, icon=cat.icon, selectable=True, selected=is_selected,
                        color=ACCENT if is_selected else None,
                    ).on("click", lambda c=cat.id: select_category(c))

        def select_category(cat_id):
            state["category_id"] = cat_id
            render_categories()
            render_products()

        def render_cart_button():
            cart_button_container.clear()
            total_items = sum(state["cart"].values())
            with cart_button_container:
                ui.button(f"Cart ({total_items})", icon="shopping_cart", on_click=open_cart, color=None) \
                    .props("unelevated id=voltrix-cart-anchor").style(f"background:{ACCENT}; color:white;")

        def render_wishlist_button():
            wishlist_button_container.clear()
            with wishlist_button_container:
                ui.button(f"Wishlist ({len(state['wishlist'])})", icon="favorite", on_click=open_wishlist, color=None) \
                    .props("unelevated outline").style(f"border:1px solid {ACCENT}; color:{ACCENT};")

        def toggle_wishlist(product, heart_icon):
            if product.id in state["wishlist"]:
                state["wishlist"].discard(product.id)
                heart_icon.props("name=favorite_border")
                heart_icon.style("color:white;")
                ui.notify(f"Removed {product.name} from wishlist", position="top")
            else:
                state["wishlist"].add(product.id)
                heart_icon.props("name=favorite")
                heart_icon.style(f"color:{FLASH_COLOR};")
                ui.notify(f"Added {product.name} to wishlist ❤", position="top")
            render_wishlist_button()

        def open_wishlist():
            render_wishlist_dialog()
            wishlist_dialog.open()

        def render_wishlist_dialog():
            wishlist_dialog.clear()
            with wishlist_dialog, ui.card().classes("w-full voltrix-glass").style("min-width:380px; max-width:480px;"):
                ui.label("Your Wishlist").classes("text-xl font-bold")
                if not state["wishlist"]:
                    ui.label("Your wishlist is empty.").classes("text-gray-500 italic")
                    ui.button("Close", on_click=wishlist_dialog.close).props("flat")
                    return

                products_by_id = {p.id: p for p in services.get_products()}
                with ui.column().classes("w-full gap-2 max-h-80 overflow-y-auto"):
                    for pid in list(state["wishlist"]):
                        product = products_by_id.get(pid)
                        if not product:
                            continue
                        with ui.row().classes("w-full items-center justify-between border-b pb-1"):
                            with ui.column().classes("gap-0"):
                                ui.label(product.name).classes("text-sm font-medium")
                                ui.label(f"₹{product.price:,.0f}").classes("text-xs").style(f"color:{ACCENT}")
                            with ui.row().classes("items-center gap-1"):
                                ui.button(icon="add_shopping_cart", on_click=lambda p=product: move_wishlist_to_cart(p)) \
                                    .props("flat dense").style(f"color:{ACCENT};")
                                ui.button(icon="delete", on_click=lambda p=product: remove_from_wishlist(p)) \
                                    .props("flat dense color=red")

                with ui.row().classes("w-full justify-end gap-2 mt-2"):
                    ui.button("Close", on_click=wishlist_dialog.close).props("flat")

        def move_wishlist_to_cart(product):
            state["wishlist"].discard(product.id)
            qty = state["cart"].get(product.id, 0) + 1
            state["cart"][product.id] = min(qty, max(product.stock, 1))
            render_cart_button()
            render_wishlist_button()
            render_wishlist_dialog()
            render_products()  # syncs heart icon state on the grid's cards
            ui.notify(f"Moved {product.name} to cart", type="positive", position="top")

        def remove_from_wishlist(product):
            state["wishlist"].discard(product.id)
            render_wishlist_button()
            render_wishlist_dialog()
            render_products()

        def qty_in_cart(product_id):
            return state["cart"].get(product_id, 0)

        def set_qty(product_id, qty, max_stock):
            qty = max(0, min(int(qty), max_stock))
            if qty == 0:
                state["cart"].pop(product_id, None)
            else:
                state["cart"][product_id] = qty
            render_cart_button()

        def add_to_cart(product: services.ProductDTO, qty_input):
            qty = int(qty_input.value or 1)
            qty = max(1, min(qty, product.stock))
            state["cart"][product.id] = qty
            render_cart_button()
            ui.notify(f"Added {qty} × {product.name} to cart", type="positive", position="top")
            ui.run_javascript("voltrixCartCelebration();")

        def build_product_card(product: services.ProductDTO):
            out_of_stock = not product.in_stock
            with ui.card().classes("w-full voltrix-glass voltrix-tilt voltrix-fade").style(
                "max-width: 260px; opacity:" + ("0.55;" if out_of_stock else "1;")
            ):
                with ui.element("div").classes("relative w-full voltrix-zoom-wrap"):
                    fallback_img = database.category_placeholder_svg_by_name(product.category_name)
                    ui.image(product.image_url).classes("w-full h-36 object-cover rounded") \
                        .props(f'error-src={fallback_img} loading=lazy')
                    with ui.row().classes("absolute top-1 left-1 gap-1"):
                        if product.is_flash_sale:
                            ui.badge("⚡ FLASH SALE", color=None).style(f"background:{FLASH_COLOR}; color:#0a0a0f;")
                        if product.is_trending:
                            ui.badge("🔥 TRENDING", color=None).style(f"background:{TREND_COLOR}; color:white;")
                    if product.discount_pct > 0:
                        ui.badge(f"-{product.discount_pct}%", color=None).classes("absolute top-1 right-1") \
                            .style(f"background:{SUCCESS}; color:#0a0a0f;")

                    in_wishlist = product.id in state["wishlist"]
                    heart_icon = ui.icon("favorite" if in_wishlist else "favorite_border") \
                        .classes("absolute bottom-1 right-1 cursor-pointer").style(
                            "background:#00000066; border-radius:50%; padding:4px; font-size:20px; "
                            f"color:{FLASH_COLOR if in_wishlist else 'white'};"
                        )
                    heart_icon.on("click", lambda p=product, h=heart_icon: toggle_wishlist(p, h))

                ui.label(product.name).classes("font-semibold text-sm mt-2 leading-tight")
                ui.label(product.brand).classes("text-xs text-gray-500")

                with ui.row().classes("items-baseline gap-2"):
                    ui.label(f"₹{product.price:,.0f}").classes("text-lg font-bold").style(f"color:{ACCENT}")
                    if product.discount_pct > 0:
                        ui.label(f"₹{product.original_price:,.0f}").classes("text-xs text-gray-400 line-through")

                if out_of_stock:
                    ui.label("Out of stock").classes("text-xs text-red-500 font-medium")
                elif product.stock <= 5:
                    ui.label(f"Only {product.stock} left!").classes("text-xs text-orange-500 font-medium")
                else:
                    ui.label("In stock").classes("text-xs text-green-600 font-medium")

                with ui.row().classes("items-center gap-2 w-full mt-1"):
                    qty_input = ui.number(value=1, min=1, max=max(product.stock, 1), format="%.0f") \
                        .props("outlined dense").classes("w-16")
                    ui.button(icon="add_shopping_cart", on_click=lambda p=product, q=qty_input: add_to_cart(p, q), color=None) \
                        .props("unelevated dense") \
                        .style(f"background:{ACCENT}; color:white;") \
                        .set_enabled(not out_of_stock)

                # live per-product bulk discount preview
                preview_label = ui.label().classes("text-xs text-gray-500 mt-1")

                def update_preview(p=product, qi=qty_input, lbl=preview_label):
                    qty = int(qi.value or 1)
                    bd = services.calculate_price(p.price, p.original_price, qty)
                    if bd.bulk_discount_pct > 0:
                        lbl.text = (f"Bulk price for {qty}: ₹{bd.final_total:,.0f} "
                                    f"(save ₹{bd.total_savings:,.0f})")
                    else:
                        lbl.text = f"Buy 10+ for 5% off, 20+ for 10% off"

                qty_input.on_value_change(lambda e, fn=update_preview: fn())
                update_preview()

        def render_products():
            product_grid.clear()
            products = services.get_products(
                search=state["search"], category_id=state["category_id"], sort=state["sort"]
            )
            with product_grid:
                if not products:
                    ui.label("No products match your search.").classes("text-gray-500 italic p-8 text-center w-full")
                    return
                with ui.row().classes("w-full gap-4 flex-wrap justify-start"):
                    for product in products:
                        build_product_card(product)
            ui.run_javascript("window.voltrixObserveFades && window.voltrixObserveFades();")

        # ---------------------------------------------------------------
        # Cart dialog
        # ---------------------------------------------------------------

        def open_cart():
            render_cart_dialog()
            cart_dialog.open()

        def render_cart_dialog():
            cart_dialog.clear()
            with cart_dialog, ui.card().classes("w-full voltrix-glass").style("min-width:420px; max-width:520px;"):
                ui.label("Your Cart").classes("text-xl font-bold")
                if not state["cart"]:
                    ui.label("Your cart is empty.").classes("text-gray-500 italic")
                    ui.button("Close", on_click=cart_dialog.close).props("flat")
                    return

                products_by_id = {p.id: p for p in services.get_products()}
                total_qty = sum(state["cart"].values())
                mrp_total = 0.0
                price_total = 0.0

                with ui.column().classes("w-full gap-2 max-h-80 overflow-y-auto"):
                    for pid, qty in list(state["cart"].items()):
                        product = products_by_id.get(pid)
                        if not product:
                            continue
                        mrp_total += product.original_price * qty
                        price_total += product.price * qty
                        with ui.row().classes("w-full items-center justify-between border-b pb-1"):
                            with ui.column().classes("gap-0"):
                                ui.label(product.name).classes("text-sm font-medium")
                                ui.label(f"₹{product.price:,.0f} × {qty}").classes("text-xs text-gray-500")
                            with ui.row().classes("items-center gap-1"):
                                qty_box = ui.number(value=qty, min=0, max=product.stock, format="%.0f") \
                                    .props("outlined dense").classes("w-16")
                                qty_box.on_value_change(
                                    lambda e, p=product: (set_qty(p.id, e.value, p.stock), render_cart_dialog())
                                )
                                ui.button(icon="delete", on_click=lambda p=product: (set_qty(p.id, 0, p.stock), render_cart_dialog())) \
                                    .props("flat dense color=red")

                breakdown = services.calculate_price(
                    unit_price=price_total / total_qty if total_qty else 0,
                    original_unit_price=mrp_total / total_qty if total_qty else 0,
                    quantity=total_qty,
                ) if total_qty else None

                ui.separator()
                with ui.column().classes("w-full gap-1"):
                    ui.label(f"Items: {total_qty}").classes("text-sm")
                    ui.label(f"MRP Total: ₹{mrp_total:,.0f}").classes("text-sm text-gray-500 line-through")
                    ui.label(f"Price Total: ₹{price_total:,.0f}").classes("text-sm")
                    if breakdown and breakdown.bulk_discount_pct > 0:
                        ui.label(
                            f"Bulk discount ({breakdown.bulk_discount_pct:.0f}% off, {total_qty} items): "
                            f"-₹{breakdown.bulk_discount_amount:,.0f}"
                        ).classes("text-sm").style(f"color:{SUCCESS};")
                    else:
                        ui.label("Buy 10+ items for 5% off, 20+ items for 10% off").classes("text-xs text-gray-400 italic")

                    final_total = (breakdown.final_total if breakdown else 0)
                    state["cart_final_total"] = final_total
                    total_savings = (mrp_total - final_total) if total_qty else 0
                    ui.label(f"Final Total: ₹{final_total:,.0f}").classes("text-lg font-bold").style(f"color:{ACCENT}")
                    if total_savings > 0:
                        ui.label(f"You save ₹{total_savings:,.0f} in total!").classes("text-sm font-medium").style(f"color:{SUCCESS};")

                ui.separator().classes("mt-2")
                ui.label("Billing Address").classes("text-sm font-bold mt-1")
                with ui.row().classes("w-full gap-2 flex-wrap mt-1"):
                    billing_name = ui.input("Full Name", value=state["billing"]["name"]) \
                        .props("outlined dense").classes("flex-grow")
                    billing_phone = ui.input("Phone", value=state["billing"]["phone"]) \
                        .props("outlined dense").classes("flex-grow")
                billing_address = ui.input("Address", value=state["billing"]["address"]) \
                    .props("outlined dense").classes("w-full mt-1")
                with ui.row().classes("w-full gap-2 flex-wrap mt-1"):
                    billing_city = ui.input("City", value=state["billing"]["city"]) \
                        .props("outlined dense").classes("flex-grow")
                    billing_state_inp = ui.input("State", value=state["billing"]["state"]) \
                        .props("outlined dense").classes("flex-grow")
                    billing_pincode = ui.input("Pincode", value=state["billing"]["pincode"]) \
                        .props("outlined dense").classes("flex-grow")

                for key, inp in (("name", billing_name), ("phone", billing_phone), ("address", billing_address),
                                 ("city", billing_city), ("state", billing_state_inp), ("pincode", billing_pincode)):
                    inp.on_value_change(lambda e, k=key: state["billing"].update({k: e.value or ""}))

                with ui.row().classes("w-full justify-end gap-2 mt-3"):
                    ui.button("Continue Shopping", on_click=cart_dialog.close).props("flat")
                    ui.button("Checkout", on_click=do_checkout, color=None).props("unelevated").style(f"background:{ACCENT}; color:white;")

        # ---------------------------------------------------------------
        # BillDesk payment redirect -- a REAL browser navigation to a
        # separate /billdesk-payment page (see billdesk.py), matching how
        # actual redirect-based gateways like BillDesk work (you leave the
        # merchant site entirely, then get redirected back with a status).
        # Cart/billing survive the navigation via app.storage.user since
        # this page's in-memory `state` is gone once the browser navigates.
        # ---------------------------------------------------------------

        def do_checkout():
            billing = state["billing"]
            required = ["name", "phone", "address", "city", "state", "pincode"]
            if any(not billing.get(k, "").strip() for k in required):
                ui.notify("Please fill in your full billing address before checkout.", type="negative", position="top")
                return
            if not state["cart"]:
                ui.notify("Your cart is empty.", type="warning", position="top")
                return

            app.storage.user["pending_order"] = {
                "cart": dict(state["cart"]),
                "billing": dict(state["billing"]),
                "amount": state.get("cart_final_total", 0),
            }
            cart_dialog.close()
            ui.navigate.to("/billdesk-payment")

        # ---------------------------------------------------------------
        # Floating chatbot -- rule-based recommendations (services.chatbot_recommend)
        # ---------------------------------------------------------------

        chat_greeted = {"done": False}

        def chat_add_to_cart(product):
            qty = state["cart"].get(product.id, 0) + 1
            state["cart"][product.id] = min(qty, max(product.stock, 1))
            render_cart_button()
            ui.notify(f"Added {product.name} to cart", type="positive", position="top")
            ui.run_javascript("voltrixCartCelebration();")

        def send_chat_message():
            query = (chat_input.value or "").strip()
            if not query:
                return
            chat_input.value = ""
            with chat_messages:
                ui.label(query).classes("text-sm").style(
                    f"background:{ACCENT}; color:white; padding:8px 12px; border-radius:10px; "
                    "align-self:flex-end; max-width:80%;"
                )
                result = services.chatbot_recommend(query)
                if result.products:
                    summary = "Here's what I found"
                    if result.matched_category:
                        summary += f" in {result.matched_category}"
                    if result.price_ceiling:
                        summary += f" under ₹{result.price_ceiling:,.0f}"
                    summary += ":"
                    ui.label(summary).classes("text-sm").style(
                        "color:#c3cbe0; background:#ffffff10; padding:8px; border-radius:8px; max-width:90%;"
                    )
                    for p in result.products:
                        fallback = database.category_placeholder_svg_by_name(p.category_name)
                        with ui.row().classes("w-full items-center gap-2").style(
                            "background:#ffffff08; border-radius:8px; padding:6px;"
                        ):
                            ui.image(p.image_url).classes("rounded") \
                                .style("width:44px; height:44px; object-fit:cover; flex-shrink:0;") \
                                .props(f'error-src={fallback}')
                            with ui.column().classes("gap-0 flex-grow"):
                                ui.label(p.name).classes("text-xs font-medium").style("color:white;")
                                ui.label(f"₹{p.price:,.0f}").classes("text-xs").style(f"color:{ACCENT};")
                            ui.button(icon="add_shopping_cart", color=None,
                                      on_click=lambda prod=p: chat_add_to_cart(prod)) \
                                .props("flat dense round").style(f"color:{ACCENT};")
                else:
                    ui.label("Sorry, I couldn't find anything matching that. Try a different category or budget!") \
                        .classes("text-sm").style(
                            "color:#c3cbe0; background:#ffffff10; padding:8px; border-radius:8px; max-width:90%;"
                        )
            ui.run_javascript(
                "setTimeout(() => { const el = document.getElementById('voltrix-chat-messages'); "
                "if (el) el.scrollTop = el.scrollHeight; }, 50);"
            )

        def toggle_chat(open_: bool):
            chat_panel.style(f"display:{'flex' if open_ else 'none'};")
            chat_toggle_btn.set_visibility(not open_)
            if open_ and not chat_greeted["done"]:
                chat_greeted["done"] = True
                with chat_messages:
                    ui.label("Hi! How may I help you?") \
                        .classes("text-sm font-semibold").style(
                            "color:white; background:#ffffff10; padding:8px; border-radius:8px; max-width:90%;"
                        )

        with ui.element("div").style("position:fixed; bottom:24px; right:calc(50% + 24px); z-index:9999;"):
            chat_panel = ui.column().classes("voltrix-glass").style(
                "width:320px; height:420px; border-radius:14px; padding:12px; "
                "display:none; flex-direction:column; box-shadow:0 8px 32px rgba(0,0,0,0.5);"
            )
            with chat_panel:
                with ui.row().classes("items-center gap-2 w-full"):
                    ui.icon("smart_toy", color=ACCENT).classes("text-2xl")
                    ui.label("Voltrix Assistant").classes("font-bold").style("color:white; flex-grow:1;")
                    ui.button(icon="close", on_click=lambda: toggle_chat(False), color=None) \
                        .props("flat dense round").style("color:white;")
                ui.separator()
                chat_messages = ui.column().classes("w-full gap-2 mt-2").props("id=voltrix-chat-messages") \
                    .style("flex-grow:1; overflow-y:auto; max-height:280px;")
                with ui.row().classes("w-full gap-1 mt-2 items-center flex-nowrap"):
                    chat_input = ui.input(placeholder='e.g. "gaming laptop under 80000"') \
                        .props("outlined dense").classes("flex-grow")
                    ui.button(icon="send", on_click=send_chat_message, color=None) \
                        .props("unelevated dense round").style(f"background:{ACCENT}; color:white;")
                chat_input.on("keydown.enter", send_chat_message)

            chat_toggle_btn = ui.button(icon="smart_toy", on_click=lambda: toggle_chat(True), color=None) \
                .props("round unelevated").classes("voltrix-icon-pulse").style(
                    f"background:linear-gradient(135deg,{ACCENT},{TREND_COLOR}); color:white; "
                    f"width:56px; height:56px; font-size:26px; box-shadow:0 4px 20px {ACCENT}88;"
                )

        # ---------------------------------------------------------------
        # Wire up search/sort/refresh
        # ---------------------------------------------------------------

        search_input.on_value_change(lambda e: (state.update(search=e.value or ""), render_products()))
        sort_select.on_value_change(lambda e: (state.update(sort=e.value), render_products()))

        def on_catalog_changed():
            render_products()

        event_bus.subscribe("catalog_changed", on_catalog_changed)
        ui.context.client.on_disconnect(lambda: event_bus.unsubscribe("catalog_changed", on_catalog_changed))

        render_categories()
        render_cart_button()
        render_wishlist_button()
        render_products()
