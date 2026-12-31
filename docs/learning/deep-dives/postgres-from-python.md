# Talking to Postgres from Python (psycopg), properly

Written 2026-12-23, after building the Tracewise worker.
Goal: understand connections, cursors and transactions, and write inserts that are safe and fast.

None of this is FastAPI. It's **psycopg**, the library that lets any Python code talk to Postgres.

---

## 1. The picture: a phone call to a records office

Postgres is a records office. Your Python code is the caller.

| Thing | In the analogy | Code |
|---|---|---|
| Connection | the phone call | `conn = psycopg.connect(DB_URL)` |
| Cursor | the notepad you use during the call | `cur = conn.cursor()` |
| Transaction | writing in pencil until you say "ink it" | `with conn.transaction():` |
| `with` | automatic tidy-up when the block ends | `with ... as x:` |

**Connection.** `DB_URL` is the phone number (host, port, user, password, database).
Making the call takes time, so a long-running program (the worker) keeps one call open.

**Cursor.** You write a question on it, Postgres answers, you read the answer off it.
`cur.execute(sql)` sends one statement, `cur.fetchone()` reads one row,
`cur.executemany(sql, rows)` runs the same statement for many rows.
`conn.execute(...)` is a **shortcut**: it makes a cursor for you, runs one statement, gives it back.

**Transaction.** Changes are a **draft** until committed. Commit = make permanent. Rollback = throw away.
`with conn.transaction():` makes the block one draft: commit at the end, rollback if anything inside fails.

**`with`.** "Use this, and clean up at the end, even after an error."

---

## 2. Two patterns in Tracewise

**One quick question per request** (auth.py):
```python
with psycopg.connect(DB_URL) as conn:              # call
    row = conn.execute("SELECT id FROM projects WHERE api_key_hash = %s", (h,)).fetchone()
                                                   # hang up (commit / rollback automatically)
```
The `with psycopg.connect()` block itself is the transaction.

**Long-running, many writes** (the worker):
```python
conn = psycopg.connect(DB_URL)                     # one call, kept open
while True:
    ...
    with conn.transaction():                       # one draft per message
        with conn.cursor() as cur:
            cur.executemany(TRACE_SQL, trace_rows)
            cur.executemany(SPAN_SQL, span_rows)   # all saved, or none
```
Here the connection never "ends", so `conn.transaction()` draws the line per message.
`conn` is a plain variable (not `with`) so it can be replaced after Postgres restarts:
a connection broken by a server restart never works again.

---

## 3. Writing SQL safely: placeholders

Never paste values into the SQL string. Use `%s` and pass values separately; psycopg fills them
in safely (no SQL injection, correct quoting):

```python
conn.execute(
    "INSERT INTO demo (id, name) VALUES (%s, %s)",
    (2, "x"),                 # a tuple, in the same order as the columns
)
```

- The tuple order must match the column list.
- `None` becomes SQL `NULL`.
- **JSONB columns:** wrap dicts with `Jsonb(value)` from `psycopg.types.json`. A plain dict raises an error.
  Keep `None` as `None` (SQL NULL), not `Jsonb(None)` (JSON `null`).

---

## 4. All or nothing, and "insert twice, keep one"

Tried in psql:

```sql
BEGIN;
INSERT INTO demo VALUES (1, 'a');
INSERT INTO demo VALUES (1, 'b');   -- fails: duplicate key
COMMIT;                             -- Postgres replies ROLLBACK: nothing saved, not even (1, 'a')

INSERT INTO demo VALUES (2, 'x') ON CONFLICT (id) DO NOTHING;   -- INSERT 0 1
INSERT INTO demo VALUES (2, 'x') ON CONFLICT (id) DO NOTHING;   -- INSERT 0 0 (skipped)
```

- After any error, Postgres marks the transaction failed; `COMMIT` turns into `ROLLBACK`.
- `ON CONFLICT (id) DO NOTHING` makes inserts **idempotent**: doing it twice = doing it once.
  This is why duplicates from SDK retries are harmless: IDs come from the SDK, so a retry has the same ID.
- If the database generated IDs (`SERIAL`), a retry would get a new ID and be stored twice.

---

## 5. Errors you'll meet (psycopg)

They come in **families**. Catch the parent when all children mean the same thing.

| Exception | Meaning | Temporary or permanent |
|---|---|---|
| `psycopg.OperationalError` | can't reach Postgres, connection lost | temporary: wait, reconnect, retry |
| `psycopg.IntegrityError` | a rule was broken: foreign key, unique, CHECK, NOT NULL | permanent |
| ↳ `psycopg.errors.ForeignKeyViolation` | e.g. project doesn't exist | permanent |
| ↳ `psycopg.errors.CheckViolation` | e.g. status not in ('success', 'fail') | permanent |
| `psycopg.DataError` | value doesn't fit (number too big for INTEGER, bad format) | permanent |
| `psycopg.ProgrammingError` | bad SQL, unknown column | a bug in your code: let it crash, fix it |

---

## 6. Changing tables later

`schema.sql` in `docker-entrypoint-initdb.d` runs **once**, when the volume is first created.
Editing it later changes nothing in the running database.

- Keep data: edit `schema.sql` **and** run the same change live with `ALTER TABLE ...`.
  That's a hand-made **migration** (tools like Alembic automate it).
- Wipe only Tracewise's database:
  `docker compose rm -sf tracewise-db && docker volume rm tracewise_tracewise_data && docker compose up -d tracewise-db`.
- Never `docker compose down -v`: it deletes **every** volume, RepoLens's too.

---

## 7. Why no ORM here

An ORM (SQLAlchemy, Django ORM) maps tables to classes and writes SQL for you.
Tracewise uses raw SQL because:
- the SQL features matter and should be visible (ON CONFLICT, JSONB, bulk inserts, later percentiles);
- there are few queries (one insert path, a few dashboard reads);
- bulk inserts are simple and fast with `executemany`;
- Pydantic already validates and shapes the data.

Cost: no automatic migrations, column lists written by hand.

---

## 8. Self-quiz

1. What's the difference between `conn.execute(...)` and `cur.execute(...)`?
2. Why does the worker use `with conn.transaction():` while auth.py doesn't?
3. A batch has 1 trace and 20 spans; span 11 breaks a CHECK rule. What's in the database afterwards?
4. Why must the worker replace `conn` after Postgres restarts?
5. Why `Jsonb(value)`, and why keep `None` unwrapped?
6. You added a column to `schema.sql`. Why does the running database not have it?

<details>
<summary>Answers</summary>

1. `conn.execute` is a shortcut that makes a cursor for one statement; a cursor is needed for `executemany`.
2. The worker's connection lives for hours, so something must mark where each message's draft starts and ends; in auth.py the `with psycopg.connect()` block already does that.
3. Nothing from that batch: the whole transaction rolls back.
4. A connection broken by a server restart can never be used again; only a new `psycopg.connect` works.
5. psycopg can't send a Python dict as JSONB on its own; `None` should be SQL NULL, not the JSON value `null`.
6. The init script only runs when the volume is first created; apply it live with `ALTER TABLE`.

</details>
