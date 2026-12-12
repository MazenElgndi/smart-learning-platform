# Importing the existing Notion SRS database

Memory Hub keeps its primary data in a local SQLite database. This folder documents the migration path from the earlier Notion database and its GitHub Actions scheduler.

## Export from Notion

1. Open the vocabulary database in Notion.
2. Use the database menu and choose **Export** → **Markdown & CSV** (CSV is sufficient for the vocabulary import).
3. Save the CSV locally. It must include the `Word` column. The importer also reads `Language`, `Current Total (hrs)`, `Review Count`, `Next Review`, and `Mastered` when present.

## Import

From the project root, after installing the base requirements:

```bash
python scripts/import_notion_csv.py /path/to/notion-export.csv --language German
```

The importer preserves each word's cumulative interval, review count, next review timestamp and mastered state. It does not invent historical review events because the Notion database did not store the full event history. A blank `Next Review` is scheduled one hour from the import time.

## Scheduler logic

`memory_os/srs.py` preserves the original grade mapping and one-year mastery cap:

- Grade 1 resets the cumulative interval to 1 hour.
- Grade 2 divides it by 2.29, with a 1-hour minimum.
- Grades 3, 4 and 5 multiply it by 2.29, 2.52 and 2.75 respectively.
- Once the cumulative interval reaches 365 × 24 hours, the word is marked mastered.

Unlike the old checkbox workflow, each grade is recorded as an immutable row in `review_events`, so review history remains available.
