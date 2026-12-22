# December 2026 plan

Deadline: **31 Dec**. Final version, agreed Fri 4 Dec and entered in the project sheet.
Tracewise shares the month with Unisnap, Python hands-on practice and reading
*Designing Data-Intensive Applications*. Assumed ~5–6 hours/week on Tracewise.
The test app (Phase 1) is treated as closed.

## Committed (as in the sheet)
- [ ] Build the backend that records every AI request step by step: ingestion API, queue and background worker (from Nov)
- [ ] Design the Python library (SDK) that apps will use to send these records in the background

## Checkpoints
| By | Done means |
|---|---|
| Tue 8 Dec | Phase 2 Learn + Try (one RepoLens question as a span tree on paper) + traces/spans tables designed |
| Fri 11 Dec | Tables created + ingestion API validates spans and returns 202 |
| Tue 15 Dec | Mid-month progress written in the sheet |
| Fri 18 Dec | Redis queue + worker writes queued spans to Postgres |
| Wed 23 Dec | SDK design doc: span API, buffering, background sending, error handling |
| 24–31 Dec | Buffer, log entry. If time is left: a first SDK version (not committed) |

## If behind (cut in this order)
1. SDK design doc (start of January instead)
2. Worker (keep ingestion API + queue; worker moves to January)
Never cut: ingestion API.

## Moved to January
Building the SDK, instrumenting RepoLens, then Phase 3 (dashboard).

## Other commitments this month (from the sheet, for capacity only)
- **Unisnap:** fix burst-photo grouping (finish, test on real photos); replace the GPTK library
  with an own Google Photos client (list, trash, restore only); faster scanning: quick rescans
  that read only newly added photos, with before/after timings (carried over from Nov).
- **DDIA book:** finish Chapter 3, Data Models and Query Languages (2nd edition numbering).
- **Python hands-on:** data handling (regex, JSON/CSV, API responses, error handling); OOP and
  exceptions (classes, inheritance, custom exceptions, try/except/finally); intermediate Python
  (comprehensions, generators, decorators).

## Rules
- I write the Tracewise code myself. Unisnap is AI-built, time-boxed.
- Check this file at the start of each week; tick boxes and move dates honestly.
