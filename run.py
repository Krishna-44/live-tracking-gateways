import os
import sys


def main() -> None:
    repo_root = os.path.dirname(os.path.abspath(__file__))
    backend_dir = os.path.join(repo_root, "backend")
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)

    from app.main import run  # noqa: PLC0415

    run()


if __name__ == "__main__":
    main()

