import random

from app.simulator.multipath import multipath_sample
from app.simulator.thermal_drift import drift
from app.utils.geometry import distance


def rssi_for(cart_xy, gw_xy, *, cart_id: str = "_anon", gateway_id: str = "_anon") -> tuple[float, bool]:
    """Generate a single RSSI sample with multipath instability.

    Returns ``(rssi_dbm, packet_lost)``. When ``packet_lost`` is true the
    caller should drop the sample (we still return a value so callers that
    want to bookkeep it can).
    """
    d = max(1.0, distance(cart_xy, gw_xy))
    base = -40 - 20 * (d / 10.0)
    noise = random.uniform(-2.5, 2.5)
    multipath, lost = multipath_sample(cart_id, gateway_id)
    return base + noise + multipath + drift(), lost
