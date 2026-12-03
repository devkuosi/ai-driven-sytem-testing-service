import math
from urllib.parse import urlsplit

def validate_plan(plan: dict) -> None:
    """
    Validate a test plan dictionary.

    Args:
        plan (dict): The test plan to validate.

    Raises:
        ValueError: If the test plan is not a dictionary.
    """
    if not isinstance(plan, dict):
        raise ValueError("The test plan must be a JSON object (dictionary).")

    plan_id = plan.get("plan_id")
    if not isinstance(plan_id, str) or not plan_id.strip():
        raise ValueError("The test plan must have a non-empty plan_id string.")

    variables = plan.get("variables", {})

    if not isinstance(variables, dict):
        raise ValueError("variables must be an object.")

    for name, definition in variables.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Variable names must be non-empty strings.")

        if definition != {"generator": "email"}:
            raise ValueError(f"Unsupported variable definition: {name}")

    steps = plan.get("steps")

    cleanup = plan.get("cleanup", [])

    if not isinstance(cleanup, list):
        raise ValueError("cleanup must be a list.")

    setup = plan.get("setup", [])

    if not isinstance(setup, list):
        raise ValueError("setup must be a list.")

    seen_ids = set()

    if not isinstance(steps, list) or not steps:
        raise ValueError("The test plan must have a non-empty steps list.")
    
    for step in setup + steps + cleanup:
        if not isinstance(step, dict):
            raise ValueError("Each step must be an object.")

        step_id = step.get("id")

        if not isinstance(step_id, str) or not step_id.strip():
            raise ValueError("Each step must have a non-empty id string.")
        
        if step_id in seen_ids:
            raise ValueError(f"Duplicate step id '{step_id}' found.")
        
        seen_ids.add(step_id)

        request = step.get("request")

        if not isinstance(request, dict):
            raise ValueError("Each step must contain a request object.")

        method = request.get("method")

        if method not in ("GET", "POST", "DELETE"):
            raise ValueError("Supported methods are GET, POST, DELETE.")    

        path = request.get("path")

        if not isinstance(path, str) or not path.startswith("/"):
            raise ValueError("Request path must start with '/'.")

        if (
            path.startswith("//")
            or "\\" in path
            or "?" in path
            or "#" in path
            or "%" in path
            or any(part in (".", "..") for part in path.split("/"))
        ):
            raise ValueError("Request path contains unsupported syntax.")
        
        assertions = step.get("assertions", [])

        if not isinstance(assertions, list):
            raise ValueError("assertions must be a list.")

        for assertion in assertions:
            if not isinstance(assertion, dict):
                raise ValueError("Each assertion must be an object.")

            assertion_type = assertion.get("type")

            if assertion_type not in ("status_code", "json_equals"):
                raise ValueError("Unsupported assertion type.")

            requirement_id = assertion.get("requirement_id")

            if not isinstance(requirement_id, str) or not requirement_id.strip():
                raise ValueError("Assertion must reference a requirement.")

            if assertion_type == "status_code":
                expected = assertion.get("equals")

                if type(expected) is not int or not 100 <= expected <= 599:
                    raise ValueError(
                        "Expected status must be an integer from 100 to 599."
                    )

            elif assertion_type == "json_equals":
                pointer = assertion.get("pointer")

                if (
                    not isinstance(pointer, str)
                    or not pointer.startswith("/")
                    or "/" in pointer[1:]
                    or "~" in pointer
                ):
                    raise ValueError(
                        "Only simple top-level pointers are supported."
                    )

                if "equals" not in assertion:
                    raise ValueError("JSON assertion must contain equals.")

def validate_target(target: dict) -> None:
    """Check the target identifier and request timeout."""
    if not isinstance(target, dict):
        raise ValueError("Target configuration must be a JSON object.")

    target_id = target.get("target_id")

    if not isinstance(target_id, str) or not target_id.strip():
        raise ValueError("target_id must be a non-empty string.")

    timeout = target.get("timeout_seconds")

    if (
        type(timeout) not in (int, float)
        or not math.isfinite(timeout)
        or timeout <= 0
    ):
        raise ValueError("timeout_seconds must be a positive finite number.")                
    
    base_url = target.get("base_url")

    if (
        not isinstance(base_url, str)
        or not base_url
        or any(character.isspace() for character in base_url)
        or "\\" in base_url
    ):
        raise ValueError("base_url must be a valid HTTP or HTTPS origin.")

    try:
        parsed = urlsplit(base_url)
        port = parsed.port
    except ValueError:
        raise ValueError("base_url contains an invalid host or port.") from None

    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or "?" in base_url
        or "#" in base_url
        or parsed.netloc.endswith(":")
        or port == 0
    ):
        raise ValueError("base_url must contain only scheme, host, and optional port.")

    max_steps = target.get("max_steps", 20)

    if type(max_steps) is not int or max_steps <= 0:
        raise ValueError("max_steps must be a positive integer.")