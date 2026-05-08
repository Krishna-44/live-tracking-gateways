from app.scanner.gateway_scanner import GatewayScanner


def test_scanner_records_and_smooths():
    s = GatewayScanner()
    for v in [-70, -71, -69, -72, -70]:
        s.record("GW-1", "AA:BB:CC", v)
    rssi_map = s.rssi_map()
    assert "GW-1" in rssi_map and "AA:BB:CC" in rssi_map["GW-1"]
    assert -72 < rssi_map["GW-1"]["AA:BB:CC"] < -68


def test_scanner_detects_overlap():
    s = GatewayScanner()
    for v in [-65, -66, -64]:
        s.record("GW-1", "AA:BB:CC", v)
        s.record("GW-2", "AA:BB:CC", v + 0.5)
    for v in [-67, -66, -68]:
        s.record("GW-1", "AA:BB:CC:02", v)
        s.record("GW-2", "AA:BB:CC:02", v - 0.3)
    overlaps = s.overlap_pairs(db_window=4.0, min_shared=2)
    assert any(set(o["gateways"]) == {"GW-1", "GW-2"} for o in overlaps)


def test_scanner_blind_spot_detection():
    s = GatewayScanner()
    for v in [-95, -96, -97]:
        s.record("GW-1", "AA:BB:CC", v)
    blind = s.blind_spots(weak_threshold=-90)
    assert "AA:BB:CC" in blind
