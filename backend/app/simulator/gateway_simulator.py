from app.simulator.rssi_generator import rssi_for


def gateway_scores(cart_xy, gateways, *, cart_id: str = "_anon") -> dict[str, float]:
    """Return ``{gateway_id: rssi_dbm}`` skipping gateways whose packet was lost this tick."""
    out: dict[str, float] = {}
    for g in gateways:
        rssi, lost = rssi_for(cart_xy, (g["x"], g["y"]), cart_id=cart_id, gateway_id=g["gateway_id"])
        if lost:
            continue
        out[g["gateway_id"]] = rssi
    return out
