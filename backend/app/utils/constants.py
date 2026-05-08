ZONE_NAMES = ["Loading", "Machine Line A", "Machine Line B", "Packing", "Warehouse", "Dispatch"]

ZONE_TRANSITIONS: dict[str, set[str]] = {
    "Loading": {"Machine Line A", "Warehouse"},
    "Machine Line A": {"Loading", "Machine Line B", "Packing"},
    "Machine Line B": {"Machine Line A", "Packing"},
    "Packing": {"Machine Line A", "Machine Line B", "Dispatch"},
    "Warehouse": {"Loading", "Dispatch"},
    "Dispatch": {"Packing", "Warehouse"},
}

