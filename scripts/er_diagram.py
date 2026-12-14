"""Generate the Tracewise ER diagram (SVG) from apps/api/schema.sql, the source of truth.

Run from the repo root:  python3 scripts/er_diagram.py
Writes docs/architecture/tracewise-er.svg. Standard library only.

Relationships:
- solid line  = a REFERENCES foreign key in the schema
- dashed line = a link column without a FK: `<name>_id` pointing to the table `<name>s`,
                or `parent_<name>_id` pointing to its own table (self-link)
"""
import re
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "apps/api/schema.sql"
OUT = ROOT / "docs/architecture/tracewise-er.svg"

COLORS = ["#4f46e5", "#0891b2", "#059669", "#b45309", "#be185d", "#7c3aed"]
KEY_COLORS = {"PK": "#b45309", "FK": "#4f46e5", "UK": "#7c3aed", "IX": "#0891b2"}
RH, HH, TW, GAP, TOP = 24, 32, 300, 140, 96
MONO = "ui-monospace, SFMono-Regular, Menlo, monospace"
INK = "#374151"


# ---------- parse ----------

def strip_comments(sql: str) -> str:
    return re.sub(r"--[^\n]*", "", sql)


def split_top_level(body: str) -> list[str]:
    parts, depth, cur = [], 0, ""
    for ch in body:
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return [" ".join(p.split()) for p in parts if p.strip()]


def parse(sql: str):
    sql = strip_comments(sql)
    tables = {}
    for m in re.finditer(r"CREATE TABLE\s+(\w+)\s*\((.*?)\)\s*;", sql, re.S | re.I):
        name, cols = m.group(1), []
        for item in split_top_level(m.group(2)):
            word = item.split()[0].upper()
            if word in {"PRIMARY", "UNIQUE", "CONSTRAINT", "FOREIGN", "CHECK"}:
                continue  # table-level constraints: not drawn
            parts = item.split()
            col = {"name": parts[0], "type": parts[1].upper(), "keys": [], "ref": None}
            up = item.upper()
            if "PRIMARY KEY" in up:
                col["keys"].append("PK")
            ref = re.search(r"REFERENCES\s+(\w+)", item, re.I)
            if ref:
                col["keys"].append("FK")
                col["ref"] = ref.group(1)
            if re.search(r"\bUNIQUE\b", up):
                col["keys"].append("UK")
            cols.append(col)
        tables[name] = cols
    for m in re.finditer(r"CREATE (?:UNIQUE )?INDEX\s+\w+\s+ON\s+(\w+)\s*\(\s*(\w+)", sql, re.I):
        for col in tables.get(m.group(1), []):
            if col["name"] == m.group(2) and not col["keys"]:
                col["keys"].append("IX")
    return tables


def relationships(tables):
    rels = []  # (from_table, from_col, to_table, enforced)
    for t, cols in tables.items():
        for c in cols:
            if c["ref"]:
                rels.append((t, c["name"], c["ref"], True))
                continue
            parent = re.fullmatch(r"parent_(\w+)_id", c["name"])
            if parent and parent.group(1) + "s" == t:
                rels.append((t, c["name"], t, False))
                continue
            link = re.fullmatch(r"(\w+)_id", c["name"])
            if link and link.group(1) + "s" in tables:
                rels.append((t, c["name"], link.group(1) + "s", False))
    return rels


# ---------- draw ----------

def line(x1, y1, x2, y2, w=1.6):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{INK}" stroke-width="{w}"/>'


def circle(cx, cy):
    return f'<circle cx="{cx}" cy="{cy}" r="5" fill="#ffffff" stroke="{INK}" stroke-width="1.6"/>'


def exactly_one(x, y, d):
    return line(x + d * 8, y - 7, x + d * 8, y + 7) + line(x + d * 14, y - 7, x + d * 14, y + 7)


def zero_or_one(x, y, d):
    return line(x + d * 8, y - 7, x + d * 8, y + 7) + circle(x + d * 19, y)


def zero_or_many(x, y, d):
    f = x + d * 12
    return line(f, y, x, y - 7) + line(f, y, x, y + 7) + circle(x + d * 19, y)


def render(tables) -> str:
    names = list(tables)
    pos = {}
    for i, t in enumerate(names):
        pos[t] = (40 + i * (TW + GAP), TOP + 40 + (i % 2 == 0) * 40)
    width = 40 + len(names) * (TW + GAP) + 40
    bottom = max(pos[t][1] + HH + RH * len(tables[t]) for t in names)
    legend_y = bottom + 50
    height = legend_y + 90

    def row_y(t, col):
        idx = [c["name"] for c in tables[t]].index(col)
        return pos[t][1] + HH + RH * idx + RH / 2

    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
         f'viewBox="0 0 {width} {height}" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif">',
         f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
         '<text x="40" y="44" font-size="20" font-weight="700" fill="#111827">Tracewise database: ER diagram</text>',
         '<text x="40" y="68" font-size="13" fill="#6b7280">Generated from apps/api/schema.sql by scripts/er_diagram.py. Do not edit by hand.</text>']

    for i, t in enumerate(names):
        x, y = pos[t]
        h = HH + RH * len(tables[t])
        s.append(f'<rect x="{x}" y="{y}" width="{TW}" height="{h}" rx="8" fill="#ffffff" stroke="#d1d5db" stroke-width="1.2"/>')
        s.append(f'<path d="M{x} {y + HH} V{y + 8} a8 8 0 0 1 8 -8 H{x + TW - 8} a8 8 0 0 1 8 8 V{y + HH} Z" fill="{COLORS[i % len(COLORS)]}"/>')
        s.append(f'<text x="{x + 12}" y="{y + 21}" font-size="14" font-weight="700" fill="#ffffff">{escape(t)}</text>')
        for r, c in enumerate(tables[t]):
            top = y + HH + RH * r
            if r:
                s.append(f'<line x1="{x}" y1="{top}" x2="{x + TW}" y2="{top}" stroke="#f0f1f3"/>')
            if c["keys"]:
                k = c["keys"][0]
                s.append(f'<text x="{x + 12}" y="{top + 16}" font-size="10.5" font-weight="700" fill="{KEY_COLORS[k]}">{"/".join(c["keys"])}</text>')
            weight = "700" if "PK" in c["keys"] else "400"
            s.append(f'<text x="{x + 52}" y="{top + 16}" font-size="12.5" font-weight="{weight}" fill="#111827" font-family="{MONO}">{escape(c["name"])}</text>')
            s.append(f'<text x="{x + TW - 12}" y="{top + 16}" font-size="11" fill="#6b7280" text-anchor="end" font-family="{MONO}">{escape(c["type"])}</text>')

    for child, col, parent, enforced in relationships(tables):
        dash = "" if enforced else ' stroke-dasharray="6 4"'
        pk = next(c["name"] for c in tables[parent] if "PK" in c["keys"])
        if child == parent:  # self-link on the right side
            x = pos[t := child][0] + TW
            y1, y2 = row_y(child, pk), row_y(child, col)
            lx = x + 62
            s.append(f'<path d="M{x} {y1} H{lx} V{y2} H{x}" fill="none" stroke="{INK}" stroke-width="1.6"{dash}/>')
            s.append(zero_or_one(x, y1, +1) + zero_or_many(x, y2, +1))
            s.append(f'<text x="{lx + 6}" y="{(y1 + y2) / 2 + 4}" font-size="11" fill="{INK}">parent of</text>')
            continue
        y1, y2 = row_y(parent, pk), row_y(child, col)
        left_to_right = pos[parent][0] < pos[child][0]
        x1 = pos[parent][0] + (TW if left_to_right else 0)
        x2 = pos[child][0] + (0 if left_to_right else TW)
        d = 1 if left_to_right else -1
        mx = (x1 + x2) / 2
        s.append(f'<path d="M{x1} {y1} H{mx} V{y2} H{x2}" fill="none" stroke="{INK}" stroke-width="1.6"{dash}/>')
        s.append(exactly_one(x1, y1, d) + zero_or_many(x2, y2, -d))
        label = "FK, cascade delete" if enforced else "no FK"
        lx = x1 + 22 if d > 0 else x1 - 130  # just past the "||" mark, above the first segment
        s.append(f'<text x="{lx}" y="{y1 - 21}" font-size="11" fill="{INK}">has</text>')
        s.append(f'<text x="{lx}" y="{y1 - 8}" font-size="10.5" fill="#6b7280">{label}</text>')

    ly = legend_y
    s.append(f'<rect x="40" y="{ly - 24}" width="{width - 80}" height="92" rx="8" fill="#f9fafb" stroke="#e5e7eb"/>')
    s.append(line(56, ly, 104, ly))
    s.append(f'<text x="114" y="{ly + 4}" font-size="12" fill="#111827">Enforced foreign key (REFERENCES in the schema)</text>')
    s.append(f'<line x1="56" y1="{ly + 24}" x2="104" y2="{ly + 24}" stroke="{INK}" stroke-width="1.6" stroke-dasharray="6 4"/>')
    s.append(f'<text x="114" y="{ly + 28}" font-size="12" fill="#111827">Stored link, no foreign key: spans are sent when they end, so they can arrive before their trace or parent</text>')
    s.append(f'<text x="56" y="{ly + 52}" font-size="12" fill="#111827"><tspan font-weight="700">||</tspan> exactly one   '
             f'<tspan font-weight="700">o|</tspan> zero or one   <tspan font-weight="700">o&lt;</tspan> zero or many   ·   '
             'PK primary key · FK foreign key · UK unique · IX indexed</text>')
    s.append("</svg>")
    return "\n".join(s)


if __name__ == "__main__":
    OUT.write_text(render(parse(SCHEMA.read_text())))
    print(f"wrote {OUT.relative_to(ROOT)}")
