# Work log

What was done on Tracewise, one entry per piece of work (usually one commit), in plain sentences.
Newest at the bottom. The date only says when it landed; it is not a daily diary.

Other files: LEARNING_LOG.md = what I learned per step · DECEMBER_PLAN.md = what I committed to.

## Where things stand (updated 23 Dec)
- Test app (RepoLens): finished and closed.
- Front door of Tracewise (the API that apps send their records to): done, reviewed, PR #8 open.
- The helper that saves records for good (the worker): done and tested. The December backend goal is met.
- Next: a design for the library apps will use to send records (the SDK).
- Deferred speed and safety fixes are listed in LATER.md, for after December.

---

### RepoLens API with a database (1 Dec)
- RepoLens can now index a repo and answer questions through two web endpoints, with everything stored in Postgres.
- A failed index is marked failed with the reason, instead of staying stuck in "queued".
- Two requests can no longer index the same repo at the same time.

### December plan (1 Dec)
- Closed the November plan and wrote the December one: build the Tracewise backend, then design the SDK.

### RepoLens web chat screen (7 Dec)
- Built a browser screen for RepoLens: paste a repo, index it, ask questions.
- Removed the old demo page. Merged all RepoLens work. The test app is done.

### Tracewise database tables (8 Dec)
- Created the tables: projects (each app that sends data), traces (one request) and spans (the steps inside a request).
- Kept them general, so any AI app can send data, not only RepoLens.
- Tracewise has its own database, separate from RepoLens's.

### Notes: HTTP status codes (14 Dec)
- Wrote a reference on which reply code to send and when (202 accepted, 401 bad key, 422 bad data, 503 try later).

### Database picture (14 Dec)
- Added a script that draws the tables and their links as a picture, so the design is easy to see.

### Tracewise front door: ingestion API + waiting line (22 Dec)
- Apps send batches of records with their key. The API checks the key, checks each record, puts the good ones in a waiting line (Redis) and replies "accepted" straight away.
- Bad records are listed back to the app instead of failing the whole batch.
- If the waiting line is down, it replies "try again later", so nothing is silently lost.
- Added Redis to the local setup and 11 automatic tests (all pass).

### Notes: Redis (22 Dec)
- Wrote a reference on Redis: how a waiting line works, how to not lose data when something crashes, saving to disk.

### Product document and plan update (22 Dec)
- Added the Tracewise product document (problem, users, requirements) and the final December plan.

### Each step now knows its app (22 Dec)
- Every step record (span) now stores which project it belongs to, so one app can never mix its data into another's.
- Updated the database picture.

### Safer reset instructions (22 Dec)
- Fixed a note that would have wiped RepoLens's database along with Tracewise's when resetting.

### The worker: saving records for good (23 Dec)
- A separate program now takes batches from the waiting line one by one and saves them in the database.
- Each batch is saved completely or not at all, and a batch sent twice is only stored once.
- If the database goes down, the worker waits and tries again until it is back; nothing is lost (tested by really stopping the database).
- Broken or impossible batches are set aside in a separate list instead of stopping the worker.
- Added 22 automatic tests, including the whole path from the app's request to rows in the database.

### Plan housekeeping (23 Dec)
- Ticked the December backend goal (API, waiting line, worker).
- Started a "later" list of speed and safety fixes, to do after the December plan.
- Wrote the learning-log entry for the ingestion API.

### Getting ready to design the SDK (23–31 Dec)
- Wrote learning notes on what an SDK is and on the building blocks of its design (marking steps, nesting, the waiting box, the background sender, retries), plus a plain-words summary.
- Added notes on Postgres from Python, Python objects and JSON, and background workers.
- Created the SDK design document with empty sections, ready to fill in.
