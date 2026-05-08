from app.paths.lane_graph import nearest_node, shortest_path
from app.paths.validator import crosses_obstacle, validate_transition


def test_lane_graph_connects_loading_to_dispatch():
    cost, path = shortest_path("LOA-1", "DIS-3")
    assert cost > 0 and len(path) >= 5
    assert path[0] == "LOA-1" and path[-1] == "DIS-3"


def test_validator_rejects_machine_endpoint():
    res = validate_transition(
        prev_x=12.0, prev_y=12.0, new_x=27.0, new_y=6.0, prev_zone="Loading", new_zone="Machine Line A"
    )
    assert res.allowed is False


def test_validator_allows_corridor_walk():
    res = validate_transition(
        prev_x=12.0, prev_y=12.0, new_x=18.0, new_y=12.0, prev_zone="Loading", new_zone="Loading"
    )
    assert res.allowed is True


def test_segment_intersection_detects_machine():
    assert crosses_obstacle(20.0, 6.0, 30.0, 6.0) is not None
