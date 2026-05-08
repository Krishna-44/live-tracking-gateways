from app.localization.confidence_engine import confidence
from app.localization.signal_smoothing import SignalSmoother


def test_signal_smoother_stable_when_input_constant():
    s = SignalSmoother()
    for _ in range(10):
        s.push("cart", "gw", -70.0)
    rssi, var, stability, n, outlier = s.stats("cart", "gw")
    assert -71 < rssi < -69
    assert var < 0.5
    assert stability > 0.95


def test_signal_smoother_rejects_extreme_outlier():
    s = SignalSmoother()
    for _ in range(8):
        s.push("cart", "gw", -70.0)
    s.push("cart", "gw", -5.0)
    rssi, _, _, _, last_outlier = s.stats("cart", "gw")
    assert last_outlier is True
    # Outlier should not pull smoothed value all the way back to -5 dBm.
    assert rssi < -40
    # And next stable sample should bring smoother back near -70.
    for _ in range(8):
        s.push("cart", "gw", -70.0)
    rssi2, _, _, _, _ = s.stats("cart", "gw")
    assert rssi2 < -65


def test_confidence_drops_when_invalid():
    c1 = confidence(0.9, True, 0.1, contributing_gateways=4, weight_concentration=0.4, outlier_rate=0.0)
    c2 = confidence(0.9, False, 0.1, contributing_gateways=4, weight_concentration=0.4, outlier_rate=0.0)
    assert c1 > c2
