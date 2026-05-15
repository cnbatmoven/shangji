from datetime import datetime, timezone

from app.services.dedup import content_hash, normalize_text, project_key


def test_normalize_text_compacts_whitespace() -> None:
    assert normalize_text("  A\n\n B\tC  ") == "A B C"


def test_content_hash_is_stable_after_whitespace_changes() -> None:
    assert content_hash("A\nB") == content_hash(" A   B ")


def test_project_key_uses_core_identity_fields() -> None:
    publish_time = datetime(2026, 5, 9, tzinfo=timezone.utc)
    assert project_key("项目A", "采购人B", publish_time) == project_key(" 项目A ", "采购人B", publish_time)
