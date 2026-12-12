from datetime import datetime, timezone

from memory_os.db import init_db
from memory_os.memory_service import create_memory, search_memories
from memory_os.srs import apply_grade, first_review_at
from memory_os.vocabulary_service import add_word, grade_word


def test_grade_formula_matches_original_scheduler():
    assert apply_grade(1.0, 3).new_total_hours == 2.29
    assert round(apply_grade(1.0, 3).gap_hours, 2) == 1.29
    assert apply_grade(10.0, 2).new_total_hours == 10.0 / 2.29
    assert apply_grade(4000.0, 5).mastered is True
    assert apply_grade(10.0, 1).gap_hours == 1.0


def test_first_review_is_one_hour_later():
    created = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    assert first_review_at(created).hour == 13


def test_memory_search_and_vocabulary_grade(tmp_path):
    db = tmp_path / "test.db"
    init_db(db)
    item = create_memory(title="German B2 goal", content="Study German vocabulary daily", tags=["German"], db_path=str(db))
    found = search_memories("German vocabulary", db_path=str(db))
    assert found and found[0]["id"] == item["id"]

    word = add_word(word="das Haus", language="German", translation="house", db_path=str(db))
    graded = grade_word(word["id"], 5, reviewed_at=datetime(2026, 1, 1, tzinfo=timezone.utc), db_path=str(db))
    assert graded["review_count"] == 1
    assert graded["current_total_hours"] == 2.75
    assert graded["mastered"] is False


def test_backup_round_trip(tmp_path):
    from memory_os.backup_service import export_backup, import_backup

    source = tmp_path / "source.db"
    target = tmp_path / "target.db"
    init_db(source)
    create_memory(title="Important decision", content="Keep a permanent memory archive", db_path=str(source))
    backup = export_backup(str(source))
    counts = import_backup(backup, str(target))
    assert counts["memories"] == 1
    assert search_memories("permanent memory", db_path=str(target))[0]["title"] == "Important decision"
