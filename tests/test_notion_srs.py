from datetime import datetime, timedelta, timezone

from memory_os.notion_srs import process_notion_pages, validate_data_source_schema


class FakeNotion:
    def __init__(self):
        self.updates = []

    def update_page(self, page_id, properties):
        self.updates.append((page_id, properties))


def props(word, status="Library", start=False, due=None, interval=None, count=None, scores=None):
    scores = scores or {}
    return {
        "Word": {"title": [{"plain_text": word}]},
        "Status": {"status": {"name": status}},
        "Start Memorizing": {"checkbox": start},
        "Added At": {"date": None},
        "Next Review": {"date": {"start": due} if due else None},
        "Interval Hours": {"number": interval},
        "Review Count": {"number": count},
        **{f"Score {i}": {"checkbox": scores.get(i, False)} for i in range(1, 6)},
    }


def page(page_id, properties):
    return {"id": page_id, "properties": properties}


def test_start_memorizing_from_library_sets_first_review_one_hour_later():
    fake = FakeNotion()
    now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
    result = process_notion_pages(
        fake,
        [page("page-1", props("ability", start=True))],
        now=now,
    )
    assert result["counts"]["started"] == 1
    update = fake.updates[0][1]
    assert update["Status"]["status"]["name"] == "Scheduled"
    assert update["Interval Hours"]["number"] == 1
    assert update["Next Review"]["date"]["start"] == (now + timedelta(hours=1)).isoformat(timespec="seconds")
    assert update["Start Memorizing"]["checkbox"] is False


def test_grade_due_scheduled_word_updates_interval_and_resets_scores():
    fake = FakeNotion()
    now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
    due = (now - timedelta(minutes=1)).isoformat()
    result = process_notion_pages(
        fake,
        [page("page-2", props("aim at", status="Scheduled", due=due, interval=1, count=2, scores={3: True}))],
        now=now,
    )
    assert result["counts"]["graded"] == 1
    update = fake.updates[0][1]
    assert update["Interval Hours"]["number"] == 2.29
    assert update["Review Count"]["number"] == 3
    assert update["Status"]["status"]["name"] == "Scheduled"
    assert update["Score 3"]["checkbox"] is False
    assert update["Next Review"]["date"]["start"] == (now + timedelta(hours=1.29)).isoformat(timespec="seconds")


def test_future_grade_is_not_processed_and_library_is_untouched():
    fake = FakeNotion()
    now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
    future = (now + timedelta(hours=3)).isoformat()
    result = process_notion_pages(fake, [
        page("future", props("future word", status="Scheduled", due=future, interval=1, scores={5: True})),
        page("library", props("library word", start=False)),
        page("new", props("new word", status="New")),
    ], now=now)
    assert result["counts"]["skipped_not_due"] == 1
    assert result["counts"]["skipped_library"] == 1
    assert result["counts"]["skipped_new"] == 1
    assert fake.updates == []


def test_multiple_scores_are_flagged_without_changing_row():
    fake = FakeNotion()
    now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
    due = (now - timedelta(minutes=1)).isoformat()
    result = process_notion_pages(
        fake,
        [page("multi", props("multiple scores", status="Scheduled", due=due, interval=1, scores={1: True, 3: True}))],
        now=now,
    )
    assert result["counts"]["invalid_multiple_scores"] == 1
    assert fake.updates == []


def test_dry_run_reports_changes_without_writing():
    fake = FakeNotion()
    result = process_notion_pages(
        fake,
        [page("page-1", props("ability", start=True))],
        now=datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc),
        dry_run=True,
    )
    assert result["counts"]["started"] == 1
    assert result["dry_run"] is True
    assert fake.updates == []



def test_minimum_interval_scores_never_schedule_zero_hours():
    fake = FakeNotion()
    now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
    due = (now - timedelta(minutes=1)).isoformat()
    for grade in (1, 2):
        fake.updates.clear()
        result = process_notion_pages(
            fake,
            [page(f"floor-{grade}", props("floor case", status="Scheduled", due=due,
                                         interval=1, count=0, scores={grade: True}))],
            now=now,
        )
        assert result["counts"]["graded"] == 1
        update = fake.updates[0][1]
        assert update["Interval Hours"]["number"] == 1
        assert update["Next Review"]["date"]["start"] == (now + timedelta(hours=1)).isoformat(timespec="seconds")


def test_validate_data_source_schema_accepts_current_vocabulary_srs_contract():
    source = {
        "properties": {
            "Word": {"type": "title"},
            "Status": {"type": "status", "status": {"options": [
                {"name": "Library"}, {"name": "New"}, {"name": "Scheduled"}, {"name": "Mastered"}
            ]}},
            "Start Memorizing": {"type": "checkbox"},
            "Added At": {"type": "date"},
            "Next Review": {"type": "date"},
            "Interval Hours": {"type": "number"},
            "Review Count": {"type": "number"},
            **{f"Score {i}": {"type": "checkbox"} for i in range(1, 6)},
        }
    }
    result = validate_data_source_schema(source)
    assert result["status_options"] == ["Library", "New", "Scheduled", "Mastered"]
    assert len(result["required_properties"]) == 12


def test_validate_data_source_schema_rejects_missing_or_wrong_properties():
    source = {"properties": {"Word": {"type": "rich_text"}}}
    try:
        validate_data_source_schema(source)
    except RuntimeError as exc:
        assert "missing properties" in str(exc)
        assert "property type mismatches" in str(exc)
    else:
        raise AssertionError("invalid schema should be rejected")



def valid_notion_schema():
    return {
        "properties": {
            "Word": {"type": "title"},
            "Status": {"type": "status", "status": {"options": [
                {"name": "Library"}, {"name": "New"}, {"name": "Scheduled"}, {"name": "Mastered"}
            ]}},
            "Start Memorizing": {"type": "checkbox"},
            "Added At": {"type": "date"},
            "Next Review": {"type": "date"},
            "Interval Hours": {"type": "number"},
            "Review Count": {"type": "number"},
            **{f"Score {i}": {"type": "checkbox"} for i in range(1, 6)},
        }
    }


def test_run_sync_validates_schema_and_reports_the_data_source(monkeypatch):
    from memory_os.notion_srs import run_sync

    class FakeNotion:
        def get_data_source(self, data_source_id):
            return {"title": [{"plain_text": "Vocabulary SRS"}], **valid_notion_schema()}

        def query_all_pages(self, data_source_id):
            return []

    fake = FakeNotion()
    monkeypatch.setattr("memory_os.notion_srs.configured_client", lambda: (fake, "source-id"))
    result = run_sync(dry_run=True)
    assert result["connection"]["schema_valid"] is True
    assert result["connection"]["data_source_title"] == "Vocabulary SRS"
    assert result["counts"]["scanned"] == 0


def test_run_sync_stops_before_query_when_schema_is_invalid(monkeypatch):
    from memory_os.notion_srs import run_sync

    class FakeNotion:
        queried = False

        def get_data_source(self, data_source_id):
            return {"properties": {"Word": {"type": "rich_text"}}}

        def query_all_pages(self, data_source_id):
            self.queried = True
            return []

    fake = FakeNotion()
    monkeypatch.setattr("memory_os.notion_srs.configured_client", lambda: (fake, "source-id"))
    try:
        run_sync()
    except RuntimeError as exc:
        assert "schema validation failed" in str(exc)
    else:
        raise AssertionError("sync should stop on an invalid Notion schema")
    assert fake.queried is False
