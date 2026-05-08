from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Alert
from app.websocket.broadcaster import broadcast_alert


async def create_alert(
    session: AsyncSession,
    alert_type: str,
    severity: str,
    message: str,
    cart_id: str | None = None,
) -> None:
    a = Alert(alert_type=alert_type, severity=severity, message=message, cart_id=cart_id)
    session.add(a)
    await session.flush()
    await broadcast_alert(
        {
            "id": a.id,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "message": a.message,
            "cart_id": a.cart_id,
            "acknowledged": a.acknowledged,
        }
    )

