from ai_test_service.test_data import build_variables, generate_email, resolve_variables


def test_generate_email_has_expected_format():
    email = generate_email()

    assert email.startswith("test-")
    assert email.endswith("@example.test")

    identifier = email.removeprefix("test-").removesuffix("@example.test")
    assert len(identifier) == 32
    assert all(character in "0123456789abcdef" for character in identifier)


def test_generate_email_returns_different_values():
    assert generate_email() != generate_email()

def test_build_variables_generates_email():
    variables = build_variables({
        "email": {"generator": "email"},
    })

    assert variables["email"].startswith("test-")
    assert variables["email"].endswith("@example.test")


def test_build_variables_accepts_empty_definitions():
    assert build_variables({}) == {}

def test_build_variables_raises_for_unsupported_definition():
    import pytest

    with pytest.raises(ValueError, match="Unsupported variable definition: username"):
        build_variables({
            "username": {"generator": "username"},
        })

def test_resolve_variables_reuses_email_in_body_and_params():
    variables = {"email": "test-123@example.test"}
    request_data = {
        "json": {"email": "{{email}}", "age": 18},
        "params": {"email": "{{email}}"},
    }

    result = resolve_variables(request_data, variables)

    assert result == {
        "json": {"email": "test-123@example.test", "age": 18},
        "params": {"email": "test-123@example.test"},
    }
    assert request_data["json"]["email"] == "{{email}}"