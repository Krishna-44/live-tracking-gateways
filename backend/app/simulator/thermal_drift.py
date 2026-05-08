import math
import time


def drift() -> float:
    return 2.0 * math.sin(time.time() / 300.0)

