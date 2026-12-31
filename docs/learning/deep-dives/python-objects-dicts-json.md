# Python objects, dicts, Pydantic and JSON, properly

Written 2026-12-23, after building the Tracewise ingestion API.
Goal: know when you have a dict, an object or a string, how to turn one into the other, and why it matters.

---

## 1. Dict vs object

In JavaScript, one thing (`{}`) plays both roles. Python splits them into two tools.

**A dict is a bag of data.**
- Any key, added at any time: `d["anything"] = 1`.
- Keys don't have to be strings: `{1: "a", (2, 3): "b"}`.
- No rules about which keys exist or what type values have.
- Good for data whose shape you **don't** control (a raw JSON request, a queue message).

**An object is an instance of a class.**
- The class decides which fields exist (`TraceIn` has `id`, `status`, ...).
- It can have **behaviour** (methods like `model_dump()`).
- It has a type you can check: `isinstance(t, TraceIn)`.
- Good for data whose shape you **know** and want enforced.

```python
d = {"id": "abc"}
d["typo_feild"] = 1        # fine, silently added

t.typo_feild               # AttributeError: TraceIn has no such field
```

Wording note: technically *everything* in Python is an object, dicts included. "Dict vs object"
means "dict vs an instance of a class you defined".

---

## 2. Dot vs brackets

In Python they are **two different mechanisms** (in JavaScript `obj.name` and `obj["name"]` are the same):

| Syntax | Name | Works on | Looks up |
|---|---|---|---|
| `x.name` | attribute access (dot notation) | objects | a field or method |
| `x["name"]` | item access | dicts, lists, strings | a key or an index |

```python
d = {"name": "chat"}
d["name"]          # "chat"
d.name             # AttributeError: 'dict' object has no attribute 'name'

t.name             # "chat"   (t is a TraceIn)
t["name"]          # TypeError: 'TraceIn' object is not subscriptable
```

Rule of thumb: **dict → brackets, object → dot.** Two details:
- A dict's *methods* still use the dot: `d.get("id")`, `d.items()`.
- `d["id"]` raises `KeyError` if missing; `d.get("id")` returns `None` instead.

---

## 3. What a Pydantic object is

A Pydantic model (`class TraceIn(BaseModel)`) is a class that **checks and converts** data.
`TraceIn.model_validate(some_dict)` gives you back a **Pydantic object**, or raises `ValidationError`.

```python
t = TraceIn.model_validate({"id": "6f1c...", "status": "success", "start_time": "2026-12-22T10:00:00Z", ...})
t.id           # UUID('6f1c...'): a real UUID object, not a string
t.start_time   # datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
```

Think of it as a dict that went through security and got its types fixed.
Converted on the way in: `"3"` → `3`, ISO date string → `datetime`, UUID string → `UUID`.

```python
from pydantic import BaseModel, Field, ValidationError

class Item(BaseModel):
    name: str
    qty: int = Field(ge=0)

try:
    Item.model_validate({"name": "pen", "qty": -5})
except ValidationError as e:
    print(e.errors()[0]["msg"])   # Input should be greater than or equal to 0
```

---

## 4. The conversions: model_dump, json.dumps, json.loads

| Function | Turns | Into |
|---|---|---|
| `obj.model_dump()` | Pydantic object | dict (UUID / datetime stay Python objects) |
| `obj.model_dump(mode="json")` | Pydantic object | dict with **only JSON-safe values** (UUID / datetime become strings) |
| `json.dumps(d)` | dict | **string** |
| `json.loads(s)` | string | dict |

Memory trick: **dump-s** sends it out as a **s**tring; **load-s** brings it back in.

```python
json.dumps(t.model_dump())               # TypeError: Object of type UUID is not JSON serializable
json.dumps(t.model_dump(mode="json"))    # works
```

**A span's journey in Tracewise:**
```
dict from request → model_validate → Pydantic object (checked)
                  → model_dump(mode="json") → clean dict
                  → json.dumps → string → Redis
                  → (worker) json.loads → dict → Postgres
```

Classic mistakes (all made while building `/ingest`):
- `mode=json` without quotes: points at the `json` **module**, not the string `"json"`.
- `{project_id, traces, spans}`: braces without `key:` make a **set**, not a dict.
- Calling `json.dumps` twice: you get a string inside a string.

---

## 5. When FastAPI validates (and why it matters)

FastAPI reads your function's **type hints** and validates the request **before your function runs**.

- `def ingest(spans: list[SpanIn])`: one bad span → FastAPI answers **422 for the whole request**.
  Your function never runs; the 49 good spans are lost.
- `def ingest(spans: list[dict[str, Any]] = [])`: FastAPI only checks "list of JSON objects".
  Your loop then validates each item with `SpanIn.model_validate` and keeps the good ones.

Strict schemas don't disappear; they move from the signature into the loop.

---

## 6. Small Python facts that came up

- **`_` as a name** means "I'm ignoring this value": `_, raw = r.brpop(...)`.
- **`Annotated[int, Depends(f)]`** must be used with `:` (a type hint), never `=` (a default value).
  With `=` FastAPI never calls `f`, so the API key check silently didn't run.
- **Top-level code runs on import.** Anything not inside a function runs as soon as another file
  imports the module. Put scripts' work in `main()` and call it under `if __name__ == "__main__":`.

---

## 7. Self-quiz

1. `t = TraceIn.model_validate(d)`. Do you read the ID with `t.id` or `t["id"]`? Why?
2. Why does `json.dumps(t.model_dump())` fail, but `json.dumps(t.model_dump(mode="json"))` works?
3. What does `json.loads` return, and where in Tracewise is it used?
4. A request has 50 spans, one invalid. With `spans: list[SpanIn]` in the signature, what does the client get?
5. What's wrong with `msg = {project_id, "traces": traces}`?
6. You need a missing key to give `None` instead of an error. Which do you use?

<details>
<summary>Answers</summary>

1. `t.id`: it's an object, and objects use dot access. `t["id"]` raises TypeError.
2. Plain `model_dump()` keeps UUID and datetime objects, which `json` can't serialise; `mode="json"` turns them into strings.
3. A dict (from a JSON string). The worker uses it on each message it pops from Redis.
4. 422 for the whole request, from FastAPI, before your code runs.
5. Mixing set syntax (`project_id`) and dict syntax (`"traces": ...`): every entry needs `"key": value`.
6. `d.get("key")`.

</details>
