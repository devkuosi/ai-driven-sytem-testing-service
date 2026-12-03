import json
from pathlib import Path
from ai_test_service.validation import validate_target

def load_target(path: str | Path) -> dict:
    "Load a target JSON file and return it as a dictionary."
    with Path(path).open(encoding="utf-8") as file:
        target = json.load(file)

    if not isinstance(target, dict):
        raise ValueError("Target JSON must be an object at the top level.")

    return target

def load_validated_target(path: str | Path) -> dict:
    """Load target configuration and validate it."""
    target = load_target(path)
    validate_target(target)
    return target    