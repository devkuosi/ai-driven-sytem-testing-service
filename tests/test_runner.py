import httpx
import pytest

from ai_test_service.runner import run_plan

def test_runner_plan(monkeypatch):
    calls=[]

    def mock_request(self, method, url, **kwargs):
        calls.append((method, url))
        response = httpx.Response(200, json={"status": "ok"})
        return response

    # Replace real HTTP requests during this test.
    monkeypatch.setattr(httpx.Client, "request", mock_request)

    plan = {
        "plan_id": "demo-health",
        "steps": [
            {
                "id": "check-health",
                "request": {
                    "method": "GET",
                    "path": "/health",
                },
            }
        ],
    }

    results = run_plan(plan)
    assert calls == [("GET", "/health")]
    assert results == [
        {"step_id": "check-health", "status_code": 200}
    ]

def test_runner_validates_entire_plan_before_sending_requests(monkeypatch):
    calls = []

    def fake_request(self, method, url, **kwargs):
        calls.append((method, url))
        return httpx.Response(200)

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "invalid-plan",
        "steps": [
            {
                "id": "valid-first-step",
                "request": {"method": "GET", "path": "/health"},
            },
            {
                "id": "invalid-second-step",
                "request": {"method": "PATCH", "path": "/users"},
            },
        ],
    }

    with pytest.raises(ValueError, match="Supported methods"):
        run_plan(plan)

    assert calls == []    

def test_runner_records_timeout(monkeypatch):
    def fake_request(self, method, url, **kwargs):
        raise httpx.ReadTimeout("Simulated timeout")

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "timeout-example",
        "steps": [
            {
                "id": "check-health",
                "request": {"method": "GET", "path": "/health"},
            }
        ],
    }

    assert run_plan(plan) == [
        {
            "step_id": "check-health",
            "error": "Request timed out",
        }
    ] 

def test_runner_records_connection_error(monkeypatch):
    def fake_request(self, method, url, **kwargs):
        raise httpx.ConnectError("Simulated connection failure")

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "connection-error-example",
        "steps": [
            {
                "id": "check-health",
                "request": {"method": "GET", "path": "/health"},
            }
        ],
    }

    assert run_plan(plan) == [
        {
            "step_id": "check-health",
            "error": "Request failed: Simulated connection failure"
        }
    ]       


def test_runner_sends_json_and_query_parameters(monkeypatch):
    calls = []

    def fake_request(self, method, url, **kwargs):
        calls.append({
            "method": method,
            "path": url,
            "params": kwargs.get("params"),
            "json": kwargs.get("json"),
        })
        return httpx.Response(200)

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "registration-example",
        "steps": [
            {
                "id": "register-user",
                "request": {
                    "method": "POST",
                    "path": "/users",
                    "json": {
                        "email": "test@example.test",
                        "age": 17,
                    },
                },
            },
            {
                "id": "find-user",
                "request": {
                    "method": "GET",
                    "path": "/users",
                    "params": {"email": "test@example.test"},
                },
            },
        ],
    }

    run_plan(plan)

    assert calls == [
        {
            "method": "POST",
            "path": "/users",
            "params": None,
            "json": {"email": "test@example.test", "age": 17},
        },
        {
            "method": "GET",
            "path": "/users",
            "params": {"email": "test@example.test"},
            "json": None,
        },
    ]    

@pytest.mark.parametrize(
    "actual, expected_passed",
    [(200, True), (500, False)],
)
def test_runner_evaluates_status_assertion(
    monkeypatch, actual, expected_passed
):
    def fake_request(self, method, url, **kwargs):
        return httpx.Response(actual)

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "health",
        "steps": [
            {
                "id": "check-health",
                "request": {"method": "GET", "path": "/health"},
                "assertions": [
                    {
                        "type": "status_code",
                        "equals": 200,
                        "requirement_id": "DEMO-HEALTH",
                    }
                ],
            }
        ],
    }

    results = run_plan(plan)

    assert results[0]["assertion_results"] == [
        {
            "requirement_id": "DEMO-HEALTH",
            "expected": 200,
            "actual": actual,
            "passed": expected_passed,
        }
    ]

@pytest.mark.parametrize(
    "body, expected_passed",
    [
        ({"items": []}, True),
        ({"items": [{"id": "unexpected-user"}]}, False),
        ({}, False),
    ],
)
def test_runner_evaluates_json_assertion(
    monkeypatch, body, expected_passed
):
    def fake_request(self, method, url, **kwargs):
        return httpx.Response(200, json=body)

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "verify-no-user",
        "steps": [
            {
                "id": "find-user",
                "request": {"method": "GET", "path": "/users"},
                "assertions": [
                    {
                        "type": "json_equals",
                        "pointer": "/items",
                        "equals": [],
                        "requirement_id": "DEMO-04",
                    }
                ],
            }
        ],
    }

    results = run_plan(plan)
    assertion = results[0]["assertion_results"][0]

    assert assertion["passed"] is expected_passed

    if "items" not in body:
        assert assertion["detail"] == "JSON field is missing: /items"


@pytest.mark.parametrize("timeout", [False, True])
def test_runner_attempts_cleanup_after_failure(monkeypatch, timeout):
    calls = []

    def fake_request(self, method, url, **kwargs):
        calls.append((method, url))

        if url == "/health":
            if timeout:
                raise httpx.ReadTimeout("Simulated timeout")
            return httpx.Response(500)

        return httpx.Response(204)

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "cleanup-after-failure",
        "steps": [
            {
                "id": "check-health",
                "request": {"method": "GET", "path": "/health"},
                "assertions": [
                    {
                        "type": "status_code",
                        "equals": 200,
                        "requirement_id": "DEMO-HEALTH",
                    }
                ],
            }
        ],
        "cleanup": [
            {
                "id": "remove-user",
                "request": {
                    "method": "DELETE",
                    "path": "/test-support/users",
                    "params": {"email": "test@example.test"},
                },
            }
        ],
    }

    results = run_plan(plan)

    assert calls == [
        ("GET", "/health"),
        ("DELETE", "/test-support/users"),
    ]

    assert results[-1] == {
        "step_id": "remove-user",
        "status_code": 204,
    }

    if timeout:
        assert results[0]["error"] == "Request timed out"
    else:
        assert results[0]["assertion_results"][0]["passed"] is False


def test_runner_continues_cleanup_after_connection_error(monkeypatch):
    calls = []

    def fake_request(self, method, url, **kwargs):
        calls.append((method, url))

        if url == "/test-support/first":
            raise httpx.ConnectError("Simulated cleanup failure")

        return httpx.Response(200 if url == "/health" else 204)

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "cleanup-resilience",
        "steps": [
            {
                "id": "check-health",
                "request": {"method": "GET", "path": "/health"},
            }
        ],
        "cleanup": [
            {
                "id": "first-cleanup",
                "request": {
                    "method": "DELETE",
                    "path": "/test-support/first",
                },
            },
            {
                "id": "second-cleanup",
                "request": {
                    "method": "DELETE",
                    "path": "/test-support/second",
                },
            },
        ],
    }

    results = run_plan(plan)

    assert calls == [
        ("GET", "/health"),
        ("DELETE", "/test-support/first"),
        ("DELETE", "/test-support/second"),
    ]
    assert results[1]["error"] == "Request failed: Simulated cleanup failure"
    assert results[2]["status_code"] == 204        


@pytest.mark.parametrize("timeout", [False, True])
def test_failed_setup_skips_tests_but_runs_cleanup(monkeypatch, timeout):
    calls = []

    def fake_request(self, method, url, **kwargs):
        calls.append(url)

        if url == "/prepare":
            if timeout:
                raise httpx.ReadTimeout("Simulated timeout")
            return httpx.Response(500)

        return httpx.Response(204)

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "setup-failure",
        "setup": [
            {
                "id": "prepare",
                "request": {"method": "POST", "path": "/prepare"},
                "assertions": [
                    {
                        "type": "status_code",
                        "equals": 201,
                        "requirement_id": "DEMO-SETUP",
                    }
                ],
            }
        ],
        "steps": [
            {
                "id": "check-health",
                "request": {"method": "GET", "path": "/health"},
            }
        ],
        "cleanup": [
            {
                "id": "cleanup",
                "request": {"method": "DELETE", "path": "/cleanup"},
            }
        ],
    }

    results = run_plan(plan)

    assert calls == ["/prepare", "/cleanup"]
    assert results[1] == {
        "step_id": "check-health",
        "status": "skipped",
        "reason": "Setup failed",
    }
    assert results[-1]["status_code"] == 204    


def test_runner_executes_setup_steps_and_cleanup_in_order(monkeypatch):
    calls = []

    def fake_request(self, method, url, **kwargs):
        calls.append((method, url))

        status = {
            "/prepare": 201,
            "/health": 200,
            "/cleanup": 204,
        }[url]

        return httpx.Response(status)

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "complete-workflow",
        "setup": [
            {
                "id": "prepare",
                "request": {"method": "POST", "path": "/prepare"},
                "assertions": [
                    {
                        "type": "status_code",
                        "equals": 201,
                        "requirement_id": "DEMO-SETUP",
                    }
                ],
            }
        ],
        "steps": [
            {
                "id": "check-health",
                "request": {"method": "GET", "path": "/health"},
            }
        ],
        "cleanup": [
            {
                "id": "cleanup",
                "request": {"method": "DELETE", "path": "/cleanup"},
            }
        ],
    }

    results = run_plan(plan)

    assert calls == [
        ("POST", "/prepare"),
        ("GET", "/health"),
        ("DELETE", "/cleanup"),
    ]
    assert [result["step_id"] for result in results] == [
        "prepare",
        "check-health",
        "cleanup",
    ]
    assert results[0]["assertion_results"][0]["passed"] is True

def test_runner_uses_target_configuration(monkeypatch):
    observed = {}

    def fake_request(self, method, url, **kwargs):
        observed["base_url"] = str(self.base_url)
        observed["timeout"] = self.timeout.read
        return httpx.Response(200)

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "health",
        "steps": [
            {
                "id": "check-health",
                "request": {"method": "GET", "path": "/health"},
            }
        ],
    }

    target = {
        "target_id": "another-test-target",
        "base_url": "http://127.0.0.1:9000",
        "timeout_seconds": 2,
    }

    run_plan(plan, target)

    assert observed["base_url"] == "http://127.0.0.1:9000"
    assert observed["timeout"] == 2

def test_runner_rejects_invalid_target_before_sending_requests(monkeypatch):
    calls = []

    def fake_request(self, method, url, **kwargs):
        calls.append((method, url))
        return httpx.Response(200)

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "health-check",
        "steps": [
            {
                "id": "check-health",
                "request": {"method": "GET", "path": "/health"},
            }
        ],
    }

    target = {
        "target_id": "demo",
        "base_url": "ftp://localhost",
        "timeout_seconds": 5,
    }

    with pytest.raises(ValueError, match="only scheme, host"):
        run_plan(plan, target)

    assert calls == []

def test_runner_rejects_oversized_plan_before_sending_requests(monkeypatch):
    calls = []

    def fake_request(self, method, url, **kwargs):
        calls.append((method, url))
        return httpx.Response(200)

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "too-many-steps",
        "setup": [
            {
                "id": "prepare",
                "request": {"method": "POST", "path": "/prepare"},
            }
        ],
        "steps": [
            {
                "id": "check-health",
                "request": {"method": "GET", "path": "/health"},
            }
        ],
        "cleanup": [
            {
                "id": "clean",
                "request": {"method": "DELETE", "path": "/cleanup"},
            }
        ],
    }

    target = {
        "target_id": "demo",
        "base_url": "http://localhost:8001",
        "timeout_seconds": 5,
        "max_steps": 2,
    }

    with pytest.raises(
        ValueError,
        match="Plan contains 3 steps; max_steps allows 2.",
    ):
        run_plan(plan, target)

    assert calls == []    

def test_runner_accepts_plan_at_step_limit(monkeypatch):
    calls = []

    def fake_request(self, method, url, **kwargs):
        calls.append((method, url))
        return httpx.Response(200)

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "at-step-limit",
        "setup": [
            {
                "id": "prepare",
                "request": {"method": "POST", "path": "/prepare"},
            }
        ],
        "steps": [
            {
                "id": "check-health",
                "request": {"method": "GET", "path": "/health"},
            }
        ],
        "cleanup": [
            {
                "id": "clean",
                "request": {"method": "DELETE", "path": "/cleanup"},
            }
        ],
    }

    target = {
        "target_id": "demo",
        "base_url": "http://localhost:8001",
        "timeout_seconds": 5,
        "max_steps": 3,
    }

    results = run_plan(plan, target)

    assert calls == [
        ("POST", "/prepare"),
        ("GET", "/health"),
        ("DELETE", "/cleanup"),
    ]
    assert len(results) == 3   

def test_runner_reuses_generated_email_for_cleanup(monkeypatch):
    calls = []

    def fake_request(self, method, url, **kwargs):
        calls.append((method, url, kwargs))
        return httpx.Response(200)

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "generated-email",
        "variables": {
            "email": {"generator": "email"},
        },
        "steps": [
            {
                "id": "register",
                "request": {
                    "method": "POST",
                    "path": "/users",
                    "json": {"email": "{{email}}", "age": 18},
                },
            }
        ],
        "cleanup": [
            {
                "id": "remove-user",
                "request": {
                    "method": "DELETE",
                    "path": "/test-support/users",
                    "params": {"email": "{{email}}"},
                },
            }
        ],
    }

    run_plan(plan)

    assert len(calls) == 2

    registration_email = calls[0][2]["json"]["email"]
    cleanup_email = calls[1][2]["params"]["email"]

    assert registration_email.startswith("test-")
    assert registration_email.endswith("@example.test")
    assert cleanup_email == registration_email

    # The original plan keeps its placeholder for future runs.
    assert plan["steps"][0]["request"]["json"]["email"] == "{{email}}"


def test_runner_rejects_unknown_variable_before_sending_requests(monkeypatch):
    calls = []

    def fake_request(self, method, url, **kwargs):
        calls.append((method, url))
        return httpx.Response(200)

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "unknown-variable",
        "steps": [
            {
                "id": "check-health",
                "request": {"method": "GET", "path": "/health"},
            },
            {
                "id": "register",
                "request": {
                    "method": "POST",
                    "path": "/users",
                    "json": {"email": "{{missing_email}}", "age": 18},
                },
            },
        ],
    }

    with pytest.raises(ValueError, match="Unknown variable: missing_email"):
        run_plan(plan)

    assert calls == []

def test_runner_records_skipped_steps_after_timeout(monkeypatch):
    calls = []

    def fake_request(self, method, url, **kwargs):
        calls.append((method, url))

        if url == "/slow":
            raise httpx.ReadTimeout("Request timed out")

        return httpx.Response(204)

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "timeout-with-skipped-step",
        "steps": [
            {
                "id": "slow-request",
                "request": {"method": "GET", "path": "/slow"},
            },
            {
                "id": "check-health",
                "request": {"method": "GET", "path": "/health"},
            },
        ],
        "cleanup": [
            {
                "id": "clean",
                "request": {"method": "DELETE", "path": "/cleanup"},
            }
        ],
    }

    results = run_plan(plan)

    assert calls == [
        ("GET", "/slow"),
        ("DELETE", "/cleanup"),
    ]

    assert results == [
        {"step_id": "slow-request", "error": "Request timed out"},
        {
            "step_id": "check-health",
            "status": "skipped",
            "reason": "Previous request failed",
        },
        {"step_id": "clean", "status_code": 204},
    ]

def test_runner_records_skipped_steps_after_setup_assertion_failure(
    monkeypatch,
):
    calls = []

    def fake_request(self, method, url, **kwargs):
        calls.append((method, url))
        return httpx.Response(500 if url == "/prepare" else 204)

    monkeypatch.setattr(httpx.Client, "request", fake_request)

    plan = {
        "plan_id": "failed-setup",
        "setup": [
            {
                "id": "prepare",
                "request": {"method": "POST", "path": "/prepare"},
                "assertions": [
                    {
                        "type": "status_code",
                        "equals": 201,
                        "requirement_id": "DEMO-SETUP",
                    }
                ],
            },
            {
                "id": "prepare-more",
                "request": {"method": "POST", "path": "/prepare-more"},
            },
        ],
        "steps": [
            {
                "id": "check-health",
                "request": {"method": "GET", "path": "/health"},
            }
        ],
        "cleanup": [
            {
                "id": "clean",
                "request": {"method": "DELETE", "path": "/cleanup"},
            }
        ],
    }

    results = run_plan(plan)

    assert calls == [
        ("POST", "/prepare"),
        ("DELETE", "/cleanup"),
    ]
    assert results[0]["assertion_results"][0]["passed"] is False
    assert results[1:] == [
        {
            "step_id": "prepare-more",
            "status": "skipped",
            "reason": "Previous setup assertion failed",
        },
        {
            "step_id": "check-health",
            "status": "skipped",
            "reason": "Setup failed",
        },
        {"step_id": "clean", "status_code": 204},
    ]        