from uuid import uuid4


def generate_email() -> str:
    """Generate a unique test email address."""
    return f"test-{uuid4().hex}@example.test"

def build_variables(definitions: dict) -> dict:
    """Build a dictionary of variables based on the provided definitions."""
    variables = {}

    for name, definition in definitions.items():
        if definition != {"generator": "email"}:
            raise ValueError(f"Unsupported variable definition: {name}")

        variables[name] = generate_email()

    return variables

def resolve_variables(value, variables: dict):
    """Recursively resolve variables in the given value using the provided dictionary of variables."""
    if isinstance(value, dict):
        return {
            key: resolve_variables(item, variables)
            for key, item in value.items()
        }

    if isinstance(value, list):
        return [
            resolve_variables(item, variables)
            for item in value
        ]

    if isinstance(value, str):
        if value.startswith("{{") and value.endswith("}}"):
            name = value[2:-2]

            if name not in variables:
                raise ValueError(f"Unknown variable: {name}")

            return variables[name]

    return value