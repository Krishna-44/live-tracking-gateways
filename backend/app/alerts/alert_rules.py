def evaluate_idle(speed: float) -> bool:
    return speed < 0.1


def evaluate_low_conf(conf: float) -> bool:
    return conf < 0.4

