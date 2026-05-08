from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.alert_engine import create_alert
from app.alerts.alert_rules import evaluate_idle, evaluate_low_conf
from app.cache import set_cart as cache_set_cart
from app.database.models import Cart, CartHistory, MovementEvent
from app.database.models_extra import FusedPosition


async def persist_cart_state(session: AsyncSession, cart: Cart, state: dict) -> None:
    prev_zone = cart.current_zone
    cart.x = state["x"]
    cart.y = state["y"]
    cart.current_zone = state["current_zone"]
    cart.speed = state["speed"]
    cart.confidence_score = state["confidence_score"]
    cart.signal_quality = state["signal_quality"]
    cart.gateway_assignment = state["gateway_assignment"]
    if hasattr(cart, "battery") and cart.battery is None:
        cart.battery = 100
    if "last_rssi" in state and hasattr(cart, "last_rssi"):
        cart.last_rssi = state.get("last_rssi") or 0.0

    session.add(
        CartHistory(
            cart_id_ref=cart.id,
            x=cart.x,
            y=cart.y,
            zone=cart.current_zone,
            confidence=cart.confidence_score,
        )
    )

    session.add(
        FusedPosition(
            cart_id=cart.cart_id,
            x=state["x"],
            y=state["y"],
            zone=state["current_zone"],
            source=state.get("fusion_source", "ble"),
            confidence=state["confidence_score"],
            camera_channel=state.get("camera_channel"),
            tag_id=state.get("tag_id"),
            ble_x=state.get("ble_x"),
            ble_y=state.get("ble_y"),
            ble_confidence=state.get("ble_confidence"),
            cam_x=None,
            cam_y=None,
            cam_confidence=state.get("camera_confidence"),
        )
    )

    if prev_zone != cart.current_zone:
        session.add(
            MovementEvent(
                asset_kind="cart",
                asset_id=cart.cart_id,
                event_type="zone_enter",
                from_zone=prev_zone,
                to_zone=cart.current_zone,
                speed=cart.speed,
                confidence=cart.confidence_score,
            )
        )
        session.add(
            MovementEvent(
                asset_kind="cart",
                asset_id=cart.beacon_id,
                event_type="zone_enter",
                from_zone=prev_zone,
                to_zone=cart.current_zone,
                speed=cart.speed,
                confidence=cart.confidence_score,
            )
        )

    if evaluate_idle(cart.speed):
        await create_alert(
            session,
            "idle_cart",
            "medium",
            f"{cart.cart_id} idle in {cart.current_zone}",
            cart.cart_id,
        )
    if evaluate_low_conf(cart.confidence_score):
        await create_alert(
            session,
            "low_confidence",
            "high",
            f"{cart.cart_id} localization confidence low",
            cart.cart_id,
        )
    if not state.get("transition_valid", True):
        await create_alert(
            session,
            "impossible_movement",
            "critical",
            f"{cart.cart_id} impossible transition rejected",
            cart.cart_id,
        )

    try:
        await cache_set_cart(
            cart.cart_id,
            {
                "cart_id": cart.cart_id,
                "beacon_id": cart.beacon_id,
                "x": cart.x,
                "y": cart.y,
                "zone": cart.current_zone,
                "confidence": cart.confidence_score,
                "speed": cart.speed,
                "fusion_source": state.get("fusion_source", "ble"),
            },
        )
    except Exception:
        pass
