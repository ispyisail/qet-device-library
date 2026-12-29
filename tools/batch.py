#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bring batches of parts and device types into the library, with a person's approval in between.

    python3 tools/batch.py run                    # check every file in inbox/ once
    python3 tools/batch.py run --watch 10         # keep looking every 10 seconds (stop with Ctrl+C)
    python3 tools/batch.py list                   # what waits in review/
    python3 tools/batch.py accept BATCH           # a person has checked it: move it into the library
    python3 tools/batch.py accept BATCH --skip A,B    # all but these; --only A,B for just these

inbox/*.csv holds parts, inbox/*.toml device types written as in types/. What passes the checks waits in
review/BATCH/ (look at parts.html and types.html). What does not is in held.csv or held.toml with the reason:
correct it and put it back in inbox/. Nothing reaches parts/ or types/ without "accept".
"""
import argparse, csv, html, io, re, shutil, sys, time, tomllib
from pathlib import Path
import qetlib

INBOX, REVIEW = qetlib.ROOT / "inbox", qetlib.ROOT / "review"
PARTS = qetlib.PARTS
COLUMNS = qetlib.PART_COLUMNS
# The names QElectroTech shows for its columns, and a few usual ones
ALIAS = {"textual description": "description", "article number": "designation", "order number": "manufacturer_reference",
         "part number": "manufacturer_reference", "catalog number": "manufacturer_reference", "device type": "device_type",
         "rated voltage": "voltage_rating", "rated current": "current_rating", "width [mm]": "width", "height [mm]": "height",
         "depth [mm]": "depth", "number of cores": "cores", "core colors": "core_colors", "gtin": "ean", "gtin/ean": "ean", "gtin / ean": "ean"}


# ---------------------------------------------------------------- reading a batch

def read_parts(path, source):
    """-> (parts, names of the columns left out)"""
    raw = path.read_bytes()
    try: text = raw.decode("utf-8-sig")
    except UnicodeDecodeError: text = raw.decode("cp1252")
    first = text.split("\n", 1)[0]
    separator = max(";,\t", key=first.count)
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=separator) if any(c.strip() for c in r)]
    if not rows: raise ValueError("the file is empty")
    def canonical(row): return [ALIAS.get(c.strip().lower(), c.strip().lower()) for c in row]
    header = canonical(rows[0]); rows = rows[1:]
    # QElectroTech's own files have a second header line with the internal names
    if rows and "manufacturer_reference" in [c.strip() for c in rows[0]]:
        header = canonical(rows[0]); rows = rows[1:]
    if "manufacturer" not in header or "manufacturer_reference" not in header:
        raise ValueError("no columns 'manufacturer' and 'order number' (manufacturer_reference)")
    twice = sorted({h for h in header if h in COLUMNS and header.count(h) > 1})
    if twice: raise ValueError(f"the same column is there twice: {', '.join(twice)}")
    parts = []
    for number, row in enumerate(rows, 1):
        p = {c: "" for c in COLUMNS}
        for h, cell in zip(header, row):
            if h in COLUMNS: p[h] = " ".join(cell.split())
        p["source"] = p["source"] or source or ""
        if len(row) > len(header): p["_row"] = f"row {number} has more cells than the header"
        parts.append(p)
    used = {i for r in rows for i, c in enumerate(r) if c.strip()}
    return parts, [h or f"column {i + 1}" for i, h in enumerate(header) if h not in COLUMNS and i in used]


def read_types(path):
    """-> [(name, text of the table, table or None, problem)]; a table that cannot be read does not stop the others"""
    out = []
    for block in re.split(r"(?m)^(?=\[\[type\]\])", path.read_text(encoding="utf-8")):
        if not block.startswith("[[type]]"): continue
        # Whatever the file claims: only "accept" marks a type as checked
        block = re.sub(r"(?m)^checked\s*=.*\n?", "", block).rstrip() + "\n"
        block = block.replace("[[type]]\n", "[[type]]\nchecked = false\n", 1)
        try:
            t = tomllib.loads(block)["type"][0]
            out.append((str(t.get("name", "")), block, t, None))
        except tomllib.TOMLDecodeError as e:
            out.append(("?", block, None, f"cannot be read: {e}"))
    if not out: raise ValueError("there is no [[type]] in it")
    return out


# ---------------------------------------------------------------- the checks

def type_problems(t, known, makers):
    """What is wrong with one new type next to the types already there."""
    for key in ("name", "text", "source", "part"):
        if not t.get(key): return [f"no {key}"]
    if t["name"].lower() in {k["name"].lower() for k in known}: return ["the library already has a type with this name"]
    boxes = {p["box"]: p for k in known for p in k["part"] if "box" in p}
    # A box that is there can be used again with other pin names, also one that this type brings itself
    drawn = {*qetlib.symbols(), *boxes, *(p["box"] for p in t["part"] if "box" in p)}
    bad = []
    for part in t["part"]:
        for w in qetlib.ways_of(part):
            if "box" in w:
                old = boxes.get(w["box"])
                if old and any(old.get(k) != w.get(k) for k in set(old) | set(w)): bad.append(f"box {w['box']} is already there with other contents")
            elif w.get("symbol") not in drawn: bad.append(f"needs a new drawing: there is no symbol {w.get('symbol')}")
    if bad: return bad
    before = set(qetlib.rules(*qetlib.library(known), makers))
    return [b for b in qetlib.rules(*qetlib.library(known + [t]), makers) if b not in before]


def waiting_types():
    names = set()
    for f in REVIEW.glob("*/types.toml"):
        names |= {t["name"] for t in tomllib.loads(f.read_text(encoding="utf-8")).get("type", [])}
    return names


def sort_parts(parts, library_types, waiting):
    """-> (good, held with reasons, number already there)"""
    have = {qetlib.part_key(p): p for p in qetlib.parts()}
    good, held, same = [], [], 0
    for p in parts:
        reasons = [p.pop("_row")] if "_row" in p else []
        reasons += qetlib.part_problems(p, library_types | waiting)
        old = have.get(qetlib.part_key(p))
        if old and not reasons:
            differs = [c for c in COLUMNS if c != "source" and old[c] != p[c]]
            if not differs: same += 1; continue
            reasons.append("already there with another " + ", ".join(differs))
        if reasons: held.append((p, "; ".join(reasons)))
        else: good.append(p); have[qetlib.part_key(p)] = p
    return good, held, same


# ---------------------------------------------------------------- the review folder

def write_csv(path, parts, extra=()):
    with open(path, "w", encoding="utf-8", newline="") as h:
        w = csv.DictWriter(h, [*extra, *COLUMNS], lineterminator="\n"); w.writeheader(); w.writerows(parts)


def parts_page(name, parts, library_types):
    e = html.escape
    shown = [c for c in COLUMNS if any(p[c] for p in parts)]
    rows = "".join("<tr>" + "".join(f"<td>{e(p[c])}{' (waits too)' if c == 'device_type' and p[c] and p[c] not in library_types else ''}</td>" for c in shown) + "</tr>" for p in parts)
    return (f'<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>{e(name)}</title><style>body{{font:15px sans-serif;margin:24px}}'
            'table{border-collapse:collapse}td,th{border:1px solid #bbb;padding:4px 8px;text-align:left}th{background:#eee}</style>'
            f'<h1>Parts to check: {e(name)}</h1><p>{len(parts)} parts. Compare each with its source.</p><table><tr>'
            + "".join(f"<th>{e(c.replace('_', ' '))}</th>" for c in shown) + f"</tr>{rows}</table></html>")


def write_pages(folder):
    """The pages a person looks at, made from what still waits in the folder."""
    known = qetlib.library()[1]
    f = folder / "types.toml"
    new = tomllib.loads(f.read_text(encoding="utf-8")).get("type", []) if f.exists() else []
    if new:
        syms, _ = qetlib.library(known + new)
        need = {w.get("symbol") or w["box"] for t in new for p in t["part"] for w in qetlib.ways_of(p)}
        old = {w.get("symbol") or w["box"] for t in known for p in t["part"] for w in qetlib.ways_of(p)}
        (folder / "types.html").write_text(qetlib.page({n: s for n, s in syms.items() if n in need - old}, new, syms), encoding="utf-8")
    else: (folder / "types.html").unlink(missing_ok=True); f.unlink(missing_ok=True)
    f = folder / "parts.csv"
    parts = qetlib.read_part_file(f) if f.exists() else []
    if parts: (folder / "parts.html").write_text(parts_page(folder.name, parts, {t["name"] for t in known}), encoding="utf-8")
    else: (folder / "parts.html").unlink(missing_ok=True); f.unlink(missing_ok=True)
    return len(parts), len(new)


def take(path, source=None):
    """One batch: check it and lay it out in review/. Returns the lines to report."""
    if path.suffix == ".csv": parts, dropped = read_parts(path, source)
    else: blocks = read_types(path)
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", path.stem).strip("-.") or "batch"
    name, n = base, 2
    while (REVIEW / name).exists(): name = f"{base}-{n}"; n += 1
    folder = REVIEW / name
    known = qetlib.library()[1]
    said = []
    if path.suffix == ".csv":
        good, held, same = sort_parts(parts, {t["name"] for t in known}, waiting_types())
        folder.mkdir(parents=True)
        if good: write_csv(folder / "parts.csv", good)
        if held: write_csv(folder / "held.csv", [dict(p, problem=why) for p, why in held], ["problem"])
        said.append(f"{len(good)} part(s) to check, {len(held)} held, {same} already in the library")
        if dropped: said.append(f"columns not taken: {', '.join(dropped)}")
        said += [f"held: {p['manufacturer']} {p['manufacturer_reference']}: {why}" for p, why in held[:10]]
        if len(held) > 10: said.append(f"... and {len(held) - 10} more in held.csv")
    else:
        makers = qetlib.makers()
        # A type that already waits in another batch counts as there
        for f in REVIEW.glob("*/types.toml"): known = known + tomllib.loads(f.read_text(encoding="utf-8")).get("type", [])
        good, held = [], []
        for tname, block, t, why in blocks:
            try: why = why or "; ".join(type_problems(t, known, makers))
            except Exception as e: why = f"not a usable table ({type(e).__name__}: {e})"
            if why: held.append((tname, block, why))
            else: good.append(block); known = known + [t]
        folder.mkdir(parents=True)
        if good: (folder / "types.toml").write_text("\n".join(good), encoding="utf-8")
        if held: (folder / "held.toml").write_text("\n".join(f"# PROBLEM: {' '.join(w.split())}\n{b}" for _, b, w in held), encoding="utf-8")
        said.append(f"{len(good)} device type(s) to check, {len(held)} held")
        said += [f"held: {n}: {w}" for n, _, w in held]
    write_pages(folder)
    shutil.move(path, folder / ("original" + path.suffix))
    return [f"{path.name} -> review/{name}", *("   " + s for s in said)]


def once(source=None, failed=None):
    """Every file in the inbox; one bad file does not stop the others."""
    status = 0
    # Types first: parts of the same delivery may need them
    for path in sorted(INBOX.glob("*"), key=lambda p: (p.suffix != ".toml", p.name)):
        if path.suffix not in (".csv", ".toml") or not path.is_file(): continue
        stamp = (path.name, path.stat().st_mtime_ns, path.stat().st_size)
        if failed is not None:
            if stamp in failed or time.time() - path.stat().st_mtime < 2: continue    # refused before, or still being written
        try: print("\n".join(take(path, source)), flush=True)
        except (ValueError, csv.Error) as e:
            print(f"{path.name}: refused, still in inbox/: {e}", flush=True); status = 1
            if failed is not None: failed.add(stamp)
    return status


def run(a):
    INBOX.mkdir(exist_ok=True); REVIEW.mkdir(exist_ok=True)
    if not a.watch: return once(a.source)
    if a.source: raise SystemExit("--source is for one run, not with --watch: put a source column in the files")
    print(f"looking in {INBOX} every {a.watch} s; stop with Ctrl+C", flush=True)
    failed = set()
    try:
        while True: once(failed=failed); time.sleep(a.watch)
    except KeyboardInterrupt: print("stopped"); return 0


def show(a):
    for folder in sorted(p for p in REVIEW.glob("*") if p.is_dir()):
        parts = len(qetlib.read_part_file(folder / "parts.csv")) if (folder / "parts.csv").exists() else 0
        f = folder / "types.toml"
        types = len(tomllib.loads(f.read_text(encoding="utf-8"))["type"]) if f.exists() else 0
        held = " (some held, see held.*)" if list(folder.glob("held.*")) else ""
        print(f"{folder.name}: {parts} part(s), {types} device type(s) to check{held}")
    return 0


def accept(a):
    folder = REVIEW / a.batch
    if Path(a.batch).name != a.batch or not folder.is_dir(): raise SystemExit(f"there is no batch {a.batch} in review/")
    only, skip = ({x.strip() for x in v.split(",") if x.strip()} if v else set() for v in (a.only, a.skip))
    chosen = lambda name: (not only or name in only) and name not in skip
    names = set()
    known = qetlib.library()[1]
    # Checked again: the library may have changed since the batch was taken
    f = folder / "types.toml"; take_t, leave_t = [], []
    for name, block, t, why in read_types(f) if f.exists() else []:
        names.add(name)
        if not chosen(name): leave_t.append(block); continue
        why = why or "; ".join(type_problems(t, known, qetlib.makers()))
        if why: raise SystemExit(f"nothing accepted. {name}: {why}")
        take_t.append(block.replace("checked = false", "checked = true", 1)); known = known + [t]
    g = folder / "parts.csv"; take_p, leave_p = [], []
    for p in qetlib.read_part_file(g) if g.exists() else []:
        names.add(p["manufacturer_reference"])
        (take_p if chosen(p["manufacturer_reference"]) else leave_p).append(p)
    unknown = (only | skip) - names
    if unknown: raise SystemExit(f"nothing accepted. Not in this batch: {', '.join(sorted(unknown))}")
    good, held, same = sort_parts(take_p, {t["name"] for t in known}, set())
    if held: raise SystemExit("nothing accepted. " + "\n".join(f"{p['manufacturer_reference']}: {why}" for p, why in held))
    if take_t:
        out = qetlib.ROOT / "types" / f"{a.batch}.toml"
        old = out.read_text(encoding="utf-8").rstrip() + "\n\n" if out.exists() else ""
        out.write_text(old + "\n".join(take_t), encoding="utf-8")
    if good:
        PARTS.mkdir(exist_ok=True); out = PARTS / f"{a.batch}.csv"
        write_csv(out, (qetlib.read_part_file(out) if out.exists() else []) + good)
    if f.exists(): f.write_text("\n".join(leave_t), encoding="utf-8")
    if g.exists(): write_csv(g, leave_p)
    write_pages(folder)
    print(f"accepted {len(good)} part(s) and {len(take_t)} device type(s); {len(leave_p) + len(leave_t)} still in review/{a.batch}")
    print("next: python3 tools/qetlib.py build && python3 tools/qetlib.py check")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    s = sub.add_parser("run"); s.set_defaults(do=run)
    s.add_argument("--watch", type=int, metavar="SECONDS"); s.add_argument("--source", help="where the parts without a source come from")
    sub.add_parser("list").set_defaults(do=show)
    s = sub.add_parser("accept"); s.set_defaults(do=accept)
    s.add_argument("batch"); s.add_argument("--only"); s.add_argument("--skip")
    a = ap.parse_args()
    return a.do(a)


if __name__ == "__main__":
    sys.exit(main())
