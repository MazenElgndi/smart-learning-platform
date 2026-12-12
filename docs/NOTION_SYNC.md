# Direct Notion SRS integration

## Confirmed existing data source

The connector-visible workspace contains the database page **Vocabulary SRS**, with data source ID:

`43162b75-199f-81dc-9688-000b613e6b89`

The live schema was read from Notion before implementing the connector. It uses these exact properties:

- `Word` (title)
- `Language` (select)
- `Status` (status: Library / New / Scheduled / Mastered)
- `Start Memorizing` (checkbox)
- `Added At` and `Next Review` (date)
- `Interval Hours` and `Review Count` (number)
- `Score 1` through `Score 5` (checkbox)
- `Unit` and `Word Code`

The connector uses the current Notion Data Sources query endpoint and Page update endpoint. The API version is configurable and defaults to `2026-03-11`.

## Configure a Notion integration

1. In Notion, create an Internal Integration.
2. Give it read-content and update-content capabilities.
3. Open the Vocabulary SRS database, choose **Connections**, and add that integration.
4. Copy the integration secret into the local `.env` file. Never commit the token or paste it into a chat.

Example:

```env
NOTION_TOKEN=secret_xxxxxxxxx
NOTION_DATA_SOURCE_ID=43162b75-199f-81dc-9688-000b613e6b89
NOTION_VERSION=2026-03-11
```

The application reads this configuration at startup. Restart the app after editing `.env`.

## Verify read and write access

```bash
python -m memory_os.notion_srs --test-connection
python -m memory_os.notion_srs --test-connection --test-write
```

The write test finds a Library row whose score checkboxes are all clear, writes its current `Score 1` value back unchanged, then reads the row again. It does not grade the word or modify review scheduling. Notion's last-edited timestamp may update because an API write was performed.

The connection test validates the live data-source schema before reading rows. It checks the title, status, date, number, and score checkbox properties needed by the scheduler, and verifies the four expected Status options when Notion returns them. A schema mismatch stops the test before any write.

The dashboard also exposes **ربط Notion → اختبار القراءة والكتابة**.

## Scheduler behavior

### Start memorizing

For a row where:
- `Status = Library`
- `Start Memorizing = checked`
- `Word` is not empty

the scheduler sets:
- `Status = Scheduled`
- `Added At = now`
- `Interval Hours = 1`
- `Review Count = 0`
- `Next Review = now + 1 hour`
- `Start Memorizing = unchecked`
- all five Score checkboxes to unchecked.

Rows in `New` are deliberately left untouched. A row with an empty Word title is never started.

### Grade a due review

For a row where `Status = Scheduled` and `Next Review <= now`, the scheduler requires exactly one checked Score checkbox.

It preserves the existing spacing formula:
- Score 1 resets the cumulative interval to 1 hour.
- Score 2 divides it by 2.29, with a 1-hour minimum.
- Score 3 multiplies it by 2.29.
- Score 4 multiplies it by 2.52.
- Score 5 multiplies it by 2.75.

If the new cumulative interval is below one year, Next Review is calculated from now using the new forward gap. If the interval reaches 8,760 hours, Status becomes Mastered and Next Review is cleared. The review count increments and all Score checkboxes are cleared.

A grade selected before the due time remains untouched until the date arrives. Multiple checked scores are reported as invalid and are not processed, so ambiguous input is never silently interpreted.
At the one-hour minimum interval, Score 1 or Score 2 still schedules a one-hour forward gap; it must not create a zero-hour/immediate review.

## Preview before applying

```bash
python -m memory_os.notion_srs --dry-run
```

The dry-run reports planned updates but does not write to Notion.

Apply the updates:

```bash
python -m memory_os.notion_srs
```

The web dashboard has the same two-step flow: **معاينة دون تعديل** followed by **تطبيق المزامنة على Notion**. The apply button asks for confirmation.

## Optional GitHub Actions scheduler

The workflow `.github/workflows/notion-srs.yml` supports:
- Scheduled runs every 15 minutes, only when repository variable `NOTION_SRS_ENABLED=true`. Every live run fetches and validates the Notion data-source schema before querying or changing any page.
- Manual dispatch defaults to preview-only.
- Manual live execution requires checking `apply_changes`.

Add repository secret:
- `NOTION_TOKEN`: the internal integration token.

Optional repository variable:
- `NOTION_DATA_SOURCE_ID`: defaults to the existing Vocabulary SRS data source ID.

Enable the automatic schedule by setting `NOTION_SRS_ENABLED` to `true`.

Do not enable the schedule until the read/write connection test and dry-run have succeeded.

## What was observed in the connected workspace during initial inspection

At the time of inspection:
- 243 records had `Status = Library` and `Language = English`.
- 1 record had `Status = New` and an empty Word title.
- 5 Library rows had `Start Memorizing` checked: `aim at`, `earn money`, `make friends with`, `regular income`, and `succeed in`.
- No row was due for review, and no score checkbox was selected.

Those five checked start flags will be initialized at the next live sync, unless the flags are unchecked before it runs.

## Safety boundaries

- The connector does not edit Word, Language, Unit, Word Code, or page content.
- It does not automatically start an empty row or a row in New status.
- It does not process scores before Next Review.
- It does not choose between multiple checked grades.
- It uses a dry-run mode before applying writes.
