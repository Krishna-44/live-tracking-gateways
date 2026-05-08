import os
import sys


def main() -> None:
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)

    from app.main import run  # noqa: PLC0415

    run()


if __name__ == "__main__":
    main()

