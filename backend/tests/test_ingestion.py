from app.ingestion.dedup import PacketDeduper
from app.ingestion.minew_parser import parse


def test_minew_parser_per_packet():
    obs = parse('{"gw":"GW-1","mac":"AA:BB:CC:DD:EE:01","rssi":-71,"ts":1714900000,"battery":87,"seq":4123}')
    assert len(obs) == 1
    assert obs[0].gateway_id == "GW-1"
    assert obs[0].rssi == -71
    assert obs[0].sequence == 4123


def test_minew_parser_batch_envelope():
    payload = (
        '{"gateway":"GW-1","ts":1714900000,'
        '"devices":[{"mac":"AA:BB:CC:DD:EE:01","rssi":-71,"battery":87,"seq":4123}]}'
    )
    obs = parse(payload)
    assert len(obs) == 1
    assert obs[0].battery == 87


def test_minew_parser_drops_invalid_rssi():
    obs = parse('{"gw":"GW-1","mac":"AA:BB:CC:DD:EE:01","rssi":42}')
    assert obs == []


def test_dedup_blocks_replays():
    d = PacketDeduper(ttl_s=10)
    assert d.is_duplicate("GW-1", "AA:BB:CC:DD:EE:01", 1, -70.0) is False
    assert d.is_duplicate("GW-1", "AA:BB:CC:DD:EE:01", 1, -70.0) is True
    assert d.is_duplicate("GW-1", "AA:BB:CC:DD:EE:01", 2, -70.0) is False


def test_dedup_seq_fallback_uses_buckets():
    d = PacketDeduper(ttl_s=10)
    assert d.is_duplicate("GW-1", "AA:BB:CC:DD:EE:01", None, -70.0, timestamp=100.0) is False
    assert d.is_duplicate("GW-1", "AA:BB:CC:DD:EE:01", None, -70.0, timestamp=100.0) is True
    assert d.is_duplicate("GW-1", "AA:BB:CC:DD:EE:01", None, -70.0, timestamp=200.0) is False
