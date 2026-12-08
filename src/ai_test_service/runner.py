import httpx

from ai_test_service.assertions import check_status_code, check_json_equals, get_json_field
from ai_test_service.test_data import build_variables, resolve_variables
from ai_test_service.validation import validate_plan, validate_target

def run_plan(plan: dict, target: dict | None = None) -> list[dict]:
    """ Execute basic requests aigainst the local demontration API.

    Args:
        plan (dict): The test plan to execute.

    Returns:
        list[dict]: A list of responses for each step in the plan.
    """
    if target is None:
        target = {
            "target_id": "demo-users-api",
            "base_url": "http://127.0.0.1:8001",
            "timeout_seconds": 5,
        }
    validate_target(target)
    validate_plan(plan)

    total_steps = sum(
        len(plan.get(phase, []))
        for phase in ("setup", "steps", "cleanup")
    )
    max_steps = target.get("max_steps", 20)

    if total_steps > max_steps:
        raise ValueError(
            f"Plan contains {total_steps} steps; "
            f"max_steps allows {max_steps}."
        )
    # Generate variables once for this run.
    variables = build_variables(plan.get("variables", {}))

    # Replace placeholders across all three phases.
    plan = {
        **plan,
        **{
            phase: resolve_variables(plan.get(phase, []), variables)
            for phase in ("setup", "steps", "cleanup")
        },
    }

    # Validate the resolved plan before sending requests.
    validate_plan(plan)

    results = []
    with httpx.Client(
        base_url=target["base_url"],
        timeout=target["timeout_seconds"],
        follow_redirects=False,
        trust_env=False,
    ) as client:
        setup_failed = False
        for phase in ("setup", "steps", "cleanup"):
            if phase == "steps" and setup_failed:
                for step in plan["steps"]:
                    results.append({
                        "step_id": step["id"],
                        "status": "skipped",
                        "reason": "Setup failed",
                    })
                continue
            for step_index, step in enumerate(plan.get(phase, [])):
                request = step["request"]
                try:
                    response = client.request(
                        method=request["method"],
                        url=request["path"],
                        params=request.get("params"),
                        json=request.get("json")
                    )
                except httpx.TimeoutException:
                    results.append({
                        "step_id": step["id"],
                        "error": "Request timed out",
                    })
                    if phase == "setup":
                        setup_failed = True
                    if phase != "cleanup":
                        remaining_steps = plan.get(phase, [])[step_index + 1:]

                        for remaining_step in remaining_steps:
                            results.append({
                                "step_id": remaining_step["id"],
                                "status": "skipped",
                                "reason": "Previous request failed",
                            })
                        break
                    continue
                except httpx.RequestError as e:
                    results.append({
                        "step_id": step["id"],
                        "error": f"Request failed: {str(e)}",
                    })
                    if phase == "setup":
                        setup_failed = True
                    if phase != "cleanup":
                        break
                    continue

                result = {
                    "step_id": step["id"],
                    "status_code": response.status_code
                }

                assertions = step.get("assertions", [])

                if assertions:
                    assertion_results = []

                    for assertion in assertions:
                        expected = assertion["equals"]
                        assertion_type = assertion["type"]
                        detail = None

                        if assertion_type == "status_code":
                            actual = response.status_code
                            passed = check_status_code(actual, expected)

                        else:
                            pointer = assertion["pointer"]

                            try:
                                body = response.json()
                            except ValueError:
                                actual = None
                                passed = False
                                detail = "Response is not valid JSON."
                            else:
                                if not isinstance(body, dict):
                                    actual = None
                                    passed = False
                                    detail = "Response JSON must be an object."
                                else:
                                    try:
                                        actual = get_json_field(body, pointer)
                                    except KeyError:
                                        actual = None
                                        passed = False
                                        detail = f"JSON field is missing: {pointer}"
                                    else:
                                        passed = check_json_equals(
                                            body, pointer, expected
                                        )

                        assertion_result = {
                            "requirement_id": assertion["requirement_id"],
                            "expected": expected,
                            "actual": actual,
                            "passed": passed,
                        }

                        if detail:
                            assertion_result["detail"] = detail

                        assertion_results.append(assertion_result)

                    result["assertion_results"] = assertion_results

                results.append(result)
                if phase == "setup" and any(
                    not a["passed"]
                    for a in result.get("assertion_results", [])
                ):
                    setup_failed = True

                    for remaining_step in plan["setup"][step_index + 1:]:
                        results.append({
                            "step_id": remaining_step["id"],
                            "status": "skipped",
                            "reason": "Previous setup assertion failed",
                        })
                    break

    return results