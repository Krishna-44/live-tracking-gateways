from app.camera.fusion import fuse_world


def test_fusion_fallback_when_no_camera():
    f = fuse_world(ble_x=10.0, ble_y=5.0, ble_confidence=0.6, cam_x=None, cam_y=None, cam_confidence=None)
    assert f.source == "ble"
    assert f.x == 10.0


def test_fusion_camera_overrides_at_high_conf():
    f = fuse_world(ble_x=10.0, ble_y=5.0, ble_confidence=0.6, cam_x=12.0, cam_y=8.0, cam_confidence=0.95, camera_channel="C1", tag_id=42)
    assert f.source == "camera"
    assert abs(f.x - 12.0) < 0.5  # 92% camera weight
    assert abs(f.y - 8.0) < 0.5
    assert f.tag_id == 42


def test_fusion_blends_at_medium_conf():
    f = fuse_world(ble_x=10.0, ble_y=5.0, ble_confidence=0.6, cam_x=14.0, cam_y=9.0, cam_confidence=0.7, camera_channel="C1", tag_id=42)
    assert f.source == "fused"
    assert 11.0 < f.x < 13.5
