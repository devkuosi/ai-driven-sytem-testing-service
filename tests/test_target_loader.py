import pytest

from ai_test_service.target_loader import load_target, load_validated_target


def test_load_target_reads_configuration(tmp_path):
    target_file = tmp_path / "target.json"
    target_file.write_text(
        '''
        {
            "target_id": "demo-users-api",
            "base_url": "http://127.0.0.1:8001",
            "timeout_seconds": 5
        }
        ''',
        encoding="utf-8",
    )

    target = load_target(target_file)

    assert target == {
        "target_id": "demo-users-api",
        "base_url": "http://127.0.0.1:8001",
        "timeout_seconds": 5,
    }


def test_load_target_rejects_array(tmp_path):
    target_file = tmp_path / "target.json"
    target_file.write_text("[]", encoding="utf-8")

    with pytest.raises(ValueError, match="Target JSON must be an object at the top level."):
        load_target(target_file)

def test_load_validated_target_accepts_valid_configuration(tmp_path):
    target_file = tmp_path / "target.json"
    target_file.write_text(
        '''
        {
            "target_id": "demo-users-api",
            "base_url": "http://127.0.0.1:8001",
            "timeout_seconds": 5
        }
        ''',
        encoding="utf-8",
    )

    target = load_validated_target(target_file)

    assert target["base_url"] == "http://127.0.0.1:8001"
    assert target["timeout_seconds"] == 5


def test_load_validated_target_rejects_invalid_port(tmp_path):
    target_file = tmp_path / "target.json"
    target_file.write_text(
        '''
        {
            "target_id": "demo-users-api",
            "base_url": "http://localhost:wrong",
            "timeout_seconds": 5
        }
        ''',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="base_url contains an invalid host or port."):
        load_validated_target(target_file)        