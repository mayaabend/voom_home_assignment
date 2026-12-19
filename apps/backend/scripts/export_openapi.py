"""Print the API schema, from which the web page's types are generated."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from src.common.settings import Settings
from src.main import create_app


def main() -> None:
    # Sample mode lets this run without a News API key, for example in CI.
    settings = Settings(_env_file=None, sample_mode=True)  # pyright: ignore[reportCallIssue]
    print(json.dumps(create_app(settings).openapi(), indent=2))


if __name__ == "__main__":
    main()
