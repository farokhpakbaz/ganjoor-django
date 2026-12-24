# Archive search and category performance

## Search contract

The website search and `/api/poems/search/?q=...` use `GanjoorPoemQuerySet.search`.
The query and stored search keys fold Arabic ي/ى and ك to Persian ی and ک, lowercase
text, and remove common spacing characters, ZWNJ/ZWJ, tatweel, superscript alef
and U+064B–U+065F marks. This intentionally matches across word boundaries.
An empty key returns no matches. Original titles and verses are not changed.
This is not stemming or ranked token search. Generic DRF `?search=` filters are
separate from these endpoints.

Stored generated columns cover ORM saves, bulk imports and SQL updates. SQLite
uses a deterministic connection function for tests; PostgreSQL uses an immutable
SQL function. Changes to normalization require a new migration to regenerate
existing keys, not just changing the function. Keep `core/search.py` in sync.

## PostgreSQL 17.6 experiment

A disposable local container held a read-only source sample selected by
`poem.id % 10 = 0`, including all verses of those poems (13,334 poems, 306,692
verses). Only literary content and related catalog metadata were copied. The
category parent column was omitted because of legacy dangling references;
search joins categories by ID, not through the parent hierarchy.

Median execution time of three `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` runs
per query after `VACUUM ANALYZE`, before and after applying migrations 0009–0010
in place. Query shape: first 30 poems ordered by title and ID, category/poet join,
distinct verse count, no poet restriction. Excludes HTTP, serialization and the
paginator's separate count. Normalization can change the matching set. These are
sample measurements, not full-archive latency guarantees.

| Term | Original (0008) | Stored keys + GIN | Plan for matches |
| --- | ---: | ---: | --- |
| ارغوان | 245.021 ms | 7.112 ms | Two bitmap index scans |
| عشق | 285.270 ms | 63.003 ms | Two bitmap index scans |
| دل | 348.440 ms | 245.747 ms | Sequential scans |

The original title OR correlated verse match scanned the verse table for every
term. Unioning matching poem IDs allows both GIN indexes to participate without
restricting verse counts. `pg_trgm` preserves substring matches unlike full-text
token search. Two-letter infixes lack an extractable trigram. An initial
expression-index prototype normalized each row during this scan (608 ms for دل),
so the final implementation trades disk and write cost for stored keys.

To inspect a new plan on a staging copy, use `python manage.py shell`:

```python
from core.models import GanjoorPoem
from django.db.models import Count

page = (GanjoorPoem.objects.search('ارغوان').select_related('category__poet')
        .annotate(verses_count=Count('verses', distinct=True))[:30])
print(page.explain(analyze=True, buffers=True, format='json'))
```

## Rollout

Back up first. Check permission to install `pg_trgm` or have the DBA install it
in the database before migration. Reserve space for table rewrites, WAL, stored
keys and GIN indexes. **0009 rewrites both tables under exclusive locks**; use
a maintenance window. 0010 is non-atomic and builds indexes concurrently, then
analyzes each table. Retry 0010 after resolving any failure; it drops and rebuilds
its own named indexes. On the sample, both migrations together took 5.35 s and
the indexes occupied 30 MB (verses) and 1,224 kB (titles), excluding stored keys.
Time and space will differ on the full archive. `python manage.py migrate core 0008`
removes the indexes, stored keys and function, leaving the shared extension in
place. Restore matching application code before restarting workers.

## PostgreSQL regression suite

Use a disposable local PostgreSQL server with a test role allowed to create
databases and install `pg_trgm`. Set `GANJOOR_TEST_PORT`, `GANJOOR_TEST_PASSWORD`
and optionally `GANJOOR_TEST_USER` (default `postgres`). Run:

```sh
python manage.py test --settings=ganjoor.postgres_test_settings
```

The concurrency test uses four separate PostgreSQL connections and a barrier
before toggling the same favorite. SQLite skips this row-lock test. The hierarchy
test covers 1,100 nested categories: one ancestor query and two queries for a
batch of categories including their subtree counts. Recursive `UNION` deduplicates
cycles; database work still scales with reachable nodes per root.
