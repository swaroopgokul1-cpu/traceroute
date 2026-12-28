"""Level 2 masking: more secret names, 12-digit IDs and Indian phone numbers.

Every value here is made up. No Docker needed.
"""
import pytest
import yaml

from tools import call_tool
from tools.mask_demo import EXAMPLES
from tools.masking import mask


@pytest.mark.parametrize("text, secret", [
    ("db_password: hunter2", "hunter2"),
    ("signing_key: hunter2", "hunter2"),
    ("ENCRYPTION_KEY=hunter2", "hunter2"),
    ("AccountKey=hunter2;", "hunter2"),
    ("DB_PASS=hunter2", "hunter2"),
    ("postgres://app:hunter2@db:5432/x", "hunter2"),
    ("jdbc:postgresql://db/x?user=a&password=hunter2", "hunter2"),
    ("Server=db;Uid=app;Pwd=hunter2", "hunter2"),
    ("https://hooks.slack.com/" + "services/T00/B00/hunter2", "hunter2"),
    ("mail asha.k@example.co.in now", "asha"),
    ("id 234567890123", "234567890123"),
    ("id 2345 6789 0123.", "6789"),
    ("id 2345-6789-0123", "6789"),
    ("call 9876543210", "9876543210"),
    ("call 09876543210", "9876543210"),
    ("call 98765 43210", "43210"),
    ("call +91-98765-43210", "43210"),
    ("call 91 98765 43210", "43210"),
    ("call 919876543210", "9876543210"),
])
def test_secret_is_hidden(text, secret):
    result = mask(text)
    assert secret not in result and "[MASKED_" in result
    assert mask(result) == result           # masking twice changes nothing more


@pytest.mark.parametrize("text", [
    "Run 42 finished, 118 shipments updated",
    "Label PKG-00000001 from hub DEL-03 unreadable after 3 attempts",
    "2026-12-23T04:00:00Z", "2026-12-23 04:00:00.123456+00:00",
    "epoch 1798390133652", "order 1234567890123456", "compass=north",
    "PASS: all checks", "primary_key: event_id", "0.123456789012", "commit 224efb0",
])
def test_ordinary_text_is_left_alone(text):
    assert mask(text) == text


def test_config_file_values():
    settings = mask(yaml.safe_load("""
        service: etl
        run_every_seconds: 30
        phone: 9876543210
        owner_id: 234567890123
        compass: north
        database: {host: db, user: app, pass: hunter2}
        signing_key: hunter2
        enabled: true
    """))
    assert settings == {
        "service": "etl", "run_every_seconds": 30, "phone": "[MASKED_PHONE]",
        "owner_id": "[MASKED_ID_NUMBER]", "compass": "north",
        "database": {"host": "db", "user": "app", "pass": "[MASKED_SECRET]"},
        "signing_key": "[MASKED_SECRET]", "enabled": True}


def test_masking_happens_inside_call_tool(tmp_path, monkeypatch):
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs" / "etl.yaml").write_text("note: ID 2345 6789 0123\nsigning_key: hunter2\n")
    monkeypatch.setenv("PLATFORM_DIR", str(tmp_path))
    assert call_tool("read_config", {"service": "etl"})["result"] == {
        "note": "ID [MASKED_ID_NUMBER]", "signing_key": "[MASKED_SECRET]"}


def test_demo_examples_are_all_masked_except_the_safe_one():
    changed = [mask(before) != before for _, before in EXAMPLES]
    assert changed == [True] * (len(EXAMPLES) - 1) + [False]
