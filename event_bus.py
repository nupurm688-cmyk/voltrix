"""
event_bus.py
------------
A minimal in-process publish/subscribe bus.

Why this exists:
    The Admin Dashboard and the Customer Store are rendered in the same
    NiceGUI page (split screen) but are built by two independent modules
    (admin.py / customer.py). When the admin edits a price, stock level,
    or discount and clicks Save, the customer-facing product grid needs
    to reflect that instantly -- without a full page reload.

    Rather than tightly coupling admin.py -> customer.py, both modules
    talk through this tiny bus:

        # customer.py, on panel build:
        event_bus.subscribe("catalog_changed", refresh_product_grid)

        # admin.py, after a successful save:
        event_bus.publish("catalog_changed")

    This keeps the modules decoupled and is trivially replaceable later
    with a real message broker (Redis pub/sub, etc.) if the system is
    split across multiple processes/workers at scale.
"""

from collections import defaultdict
from typing import Callable, DefaultDict, List

_subscribers: DefaultDict[str, List[Callable]] = defaultdict(list)


def subscribe(event_name: str, callback: Callable) -> None:
    _subscribers[event_name].append(callback)


def unsubscribe(event_name: str, callback: Callable) -> None:
    if callback in _subscribers[event_name]:
        _subscribers[event_name].remove(callback)


def publish(event_name: str, *args, **kwargs) -> None:
    for callback in list(_subscribers[event_name]):
        try:
            callback(*args, **kwargs)
        except Exception as exc:  # pragma: no cover - defensive, UI callbacks shouldn't crash the bus
            print(f"[event_bus] subscriber for '{event_name}' raised: {exc}")
