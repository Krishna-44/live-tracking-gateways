from app.api.dashboard_compat import zone_name, zone_slug


def test_zone_slug_roundtrip():
    assert zone_slug("Loading") == "loading"
    assert zone_slug("Machine Line A") == "mla"
    assert zone_name("loading") == "Loading"
    assert zone_name("mla") == "Machine Line A"


def test_unknown_zone_passthrough():
    assert zone_slug("Unknown Zone") == "unknown_zone"
    assert zone_name("aisle") == "Transit"
