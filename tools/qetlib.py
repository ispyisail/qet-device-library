#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build and check the library: device types and symbols from the tables in types/ and symbols/.

    python3 tools/qetlib.py build              # writes build/elements, build/devicetypes, build/index.html
    python3 tools/qetlib.py check              # the library's own rules; exit status 1 on a problem
    python3 tools/qetlib.py check --qet-source DIR --qet BINARY   # also QElectroTech's two checkers

Python 3.11 or later, standard library only.
"""
import argparse, csv, fnmatch, glob, html, io, math, os, re, shutil, subprocess, sys, tomllib, uuid
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build"
PARTS = ROOT / "parts"
# QElectroTech's names for the columns, and the source. No prices, suppliers or stock numbers: those are one company's own
PART_COLUMNS = ["manufacturer", "manufacturer_reference", "description", "designation", "device_type", "category", "voltage_rating",
                "current_rating", "width", "height", "depth", "cores", "core_colors", "section", "ean", "source"]
# The colour codes QElectroTech knows (IEC 60757), for the cores of a cable
# A core with a printed number carries that number instead: 1|2|3|GNYE
CORE_COLORS = {"BK", "BN", "GY", "BU", "GNYE", "GN", "RD", "OG", "YE", "VT", "WH", "PK", "TQ", "GD", "SR"}
COLLECTION = "qet_device_library"                     # the folder in QElectroTech's company collection
LOCATION = f"company://{COLLECTION}/"
NAMESPACE = uuid.UUID("7c1f0a4e-3c1b-5d0e-9a55-0d9a3f6f2b10")
PITCH = 20                                     # between two poles
INFO = "Author: The qet-device-library contributors\nLicense: see ELEMENTS.LICENSE (CC BY 3.0; free to use in any drawing)"
FOLDERS = {"contacts": "Contacts", "coils": "Coils", "protection": "Protection", "operators": "Operators, lamps and sensors",
           "power": "Power", "connections": "Terminals and connectors", "plc": "PLC", "sheet_references": "Sheet references",
           "boxes": "Boxes (made from the device types)"}
# The letter QElectroTech starts a label with (after IEC 81346-2), by folder; then the symbols of a folder that differ
# from it. Give the symbols of one device the same letter where possible, or it is offered two labels.
LETTERS = {"coils": "K", "protection": "Q", "operators": "S", "power": "M", "connections": "X", "boxes": "K", "contacts": ""}
SYMBOL_LETTERS = {
    "protection": {"F": "fuse_* overload_* rcd_*"},
    "operators": {"P": "lamp", "B": "sensor_* level_switch_* limit_* pressure_switch_*"},
    "power": {"P": "ammeter voltmeter", "B": "current_transformer load_cell_*", "E": "luminaire_*", "Q": "valve*"},
    "contacts": {"S": "light_switch_*"},
    "boxes": {"B": "*_sensor_* cable_pull_* lock_sw_* rfid_sw_* transponder_sw_* light_curtain_* scanner_* load_cell_tx_* transmitter_*",
              "F": "fuse_* spd_*", "T": "psu_* drive_* brake_rectifier_*", "Q": "soft_starter_*",
              "P": "hmi_* energy_meter_* weigh_ind_* board_* analog_out_*", "M": "motor_inverter_* brake_coil_*", "S": "keypad_*"}}


def uid(*key):
    """The same uuid on every build, so a rebuilt symbol is still the same symbol."""
    return "{%s}" % uuid.uuid5(NAMESPACE, "/".join(map(str, key)))


def num(v):
    return f"{v:.2f}".rstrip("0").rstrip(".") if v % 1 else str(int(v))


# ---------------------------------------------------------------- reading

def load(folder):
    data = {}
    for f in sorted(glob.glob(str(ROOT / folder / "*.toml"))):
        with open(f, "rb") as h:
            data[Path(f).name] = tomllib.load(h)
    return data


def shapes_of(lines, dx=0.0, last=0.0):
    """'line 0 -30 0 -10 thin' -> (kind, numbers, words, styles), moved dx to the right."""
    out = []
    for line in lines:
        line = re.sub(r"\{last([+-][\d.]+)?\}", lambda m: str(last + float(m.group(1) or 0)), line)
        kind, *rest = line.split()
        styles = {w for w in rest if w in ("thin", "dashed", "filled")} if kind != "text" else set()
        count = 3 if kind == "text" else None
        numbers = [float(w) for w in (rest[:count] if count else [w for w in rest if w not in styles])]
        words = " ".join(rest[3:]) if kind == "text" else ""
        if kind in ("line", "poly", "shape"):
            numbers = [n + dx if i % 2 == 0 else n for i, n in enumerate(numbers)]
        elif kind in ("rect", "circle", "arc", "text"):
            numbers[0] += dx
        else:
            raise SystemExit(f"unknown shape: {line}")
        out.append((kind, numbers, words, styles))
    return out


def symbols():
    """Every drawn symbol by name; a drawing with poles = [1, 3] gives name_1p and name_3p."""
    result = {}
    for file, table in load("symbols").items():
        for base, d in table.items():
            variants = d.get("poles")
            for poles in variants or [1]:
                name = f"{base}_{poles}p" if variants else base
                last = (poles - 1) * PITCH
                shapes = [s for p in range(poles) for s in shapes_of(d["pole"], p * PITCH, last)]
                if poles > 1:
                    shapes += shapes_of(d.get("once", []), 0, last)
                pins, n = [], 0
                for p in range(poles):
                    for pin in d["pins"]:
                        x, y, side, *more = pin.split()
                        n += 1
                        pins.append(dict(name=str(n), x=float(x) + p * PITCH, y=float(y), side=side,
                                         kind=next((w for w in more if w in ("No", "Nc", "Common")), "Generic"),
                                         hidden="hidden" in more))
                names = {k: d[k] for k in ("en", "de", "fr")}
                if variants and len(variants) > 1:
                    names = {"en": f"{d['en']}, {poles} pole{'s' if poles > 1 else ''}", "de": f"{d['de']}, {poles}-polig",
                             "fr": f"{d['fr']}, {poles} pôle{'s' if poles > 1 else ''}"}
                result[name] = dict(d, name=name, names=names, shapes=shapes, pins=pins, poles=poles, file=file)
    return result


def box_symbol(type_name, part):
    """A symbol made from a type's list of terminals: no drawing by hand."""
    top, bottom = part.get("top", "").split(), part.get("bottom", "").split()
    long = max((len(p) for p in top + bottom), default=1)
    pitch = 20 if long <= 3 else 40
    width = max(len(top), len(bottom), 2) * pitch
    x0 = -pitch / 2
    pins = [dict(name=p, x=i * pitch, y=-40.0, side="n", kind="Generic", hidden=False) for i, p in enumerate(top)]
    pins += [dict(name=p, x=i * pitch, y=40.0, side="s", kind="Generic", hidden=False) for i, p in enumerate(bottom)]
    shapes = [("rect", [x0, -25.0, float(width), 50.0], "", set())]
    shapes += [("line", [p["x"], p["y"], p["x"], math.copysign(25, p["y"])], "", set()) for p in pins]
    shapes += [("text", [x0 + 6, 4.0, 9.0], part.get("title", ""), set())]
    ios = [("entree_digitale", a) for a in part.get("inputs", "").split()] + \
          [("sortie_digitale", a) for a in part.get("outputs", "").split()]
    kind = part.get("kind", "")
    text = part["title"] + ", " + type_name
    return dict(name=part["box"], names={"en": part.get("name", "")}, folder="boxes", shapes=shapes, pins=pins,
                link=f"master {kind}" if kind else "simple", label=[x0 - 8, -29], function=[x0 - 10, -14],
                ios=ios, table_x=x0 + width + 40, poles=1, file="types", made_from=text)


def on_first_pin(s):
    """Move the drawing so that its insertion point is its top left terminal: it then snaps onto a wire."""
    dx, dy = min(((p["x"], p["y"]) for p in s["pins"]), key=lambda q: (q[1], q[0]))
    shapes = []
    for kind, n, words, styles in s["shapes"]:
        count = len(n) if kind in ("line", "poly", "shape") else 2
        shapes.append((kind, [v - (dx, dy)[i % 2] if i < count else v for i, v in enumerate(n)], words, styles))
    s["shapes"] = shapes
    for p in s["pins"]:
        p["x"] -= dx; p["y"] -= dy
    for key in ("label", "label_right", "label_up", "function", "function_right"):
        if key in s: s[key] = [s[key][0] - dx, s[key][1] - dy]
    s["shift"] = (dx, dy)
    return s


def ways_of(part):
    return part.get("ways") or [part]


def library(types=None):
    """The symbols and the device types: those of types/, or the given ones."""
    drawn = symbols()
    if types is None: types = [dict(t, file=file) for file, table in load("types").items() for t in table["type"]]
    boxes = {part["box"]: box_symbol(t["name"], part) for t in types for part in t["part"] if "box" in part}
    syms = {n: on_first_pin(s) for n, s in {**drawn, **boxes}.items()}
    clear_of_table(syms, types)
    return syms, types


def clear_of_table(syms, types):
    """QElectroTech centres the table of contacts under the label of the symbol that owns them. Where a type has
    such contacts, move the label left by about half that table, and the function text above the label.
    Not for a coil, nor a box, which QElectroTech counts as a coil: coils stand close together, and the table would
    cover the wire next to it. In a project, let QElectroTech put their tables at the bottom of the sheet (see README.md)."""
    for t in types:
        links = [syms[w.get("symbol") or w["box"]]["link"] for p in t["part"][1:] for w in ways_of(p)]
        if not any(l.startswith("slave") for l in links): continue
        for w in ways_of(t["part"][0]):
            s = syms[w.get("symbol") or w["box"]]
            if s.get("moved") or "label" not in s or s["link"] in ("master plc", "master coil"): continue
            x, y = min(s["label"][0], left_edge(s) - 40), s["label"][1]
            s["label"], s["function"], s["moved"] = [x, y], [x - 2, y - 15], True


# ---------------------------------------------------------------- parts

def read_part_file(path):
    with open(path, encoding="utf-8", newline="") as h:
        return [{c: r.get(c) or "" for c in PART_COLUMNS} for r in csv.DictReader(h)]


def parts():
    return [p for f in sorted(PARTS.glob("*.csv")) for p in read_part_file(f)]


def part_key(p):
    """The same part, however its number is written: 100-C09 EJ10 is 100C09EJ10."""
    return (p["manufacturer"].lower(), re.sub(r"[\s-]+", "", p["manufacturer_reference"]).lower())


def part_problems(p, types):
    bad = [f"no {what}" for c, what in (("manufacturer", "manufacturer"), ("manufacturer_reference", "order number"),
                                         ("description", "description"), ("source", "source")) if not p[c]]
    if p["device_type"] and p["device_type"] not in types: bad.append(f"there is no device type {p['device_type']}")
    for c in ("width", "height", "depth"):
        if p[c] and not re.fullmatch(r"\d+(\.\d+)?", p[c]): bad.append(f"{c} is not a number in mm: {p[c]}")
    if p["cores"] and not re.fullmatch(r"[1-9]\d*", p["cores"]): bad.append(f"cores is not a whole number: {p['cores']}")
    if p["core_colors"]:
        colors = p["core_colors"].split("|")
        if unknown := [c for c in colors if c not in CORE_COLORS and not re.fullmatch(r"[1-9]\d?", c)]: bad.append(f"not a colour code QElectroTech knows: {', '.join(unknown)}")
        if p["cores"] != str(len(colors)): bad.append(f"{len(colors)} core colours for {p['cores'] or 'an unknown number of'} cores")
    if p["ean"]:
        d = [int(c) for c in p["ean"]] if re.fullmatch(r"[0-9]{8}|[0-9]{12,14}", p["ean"]) else []
        if not d or sum(v * (3 if i % 2 else 1) for i, v in enumerate(reversed(d))) % 10: bad.append(f"the EAN is not valid: {p['ean']}")
    return bad


def material_list(rows):
    """The parts as QElectroTech writes its own list: a line for people, a line with its names, then the parts."""
    columns = [c for c in PART_COLUMNS if c != "source"]
    shown = {"manufacturer_reference": "Order number", "description": "Textual description", "designation": "Article number",
             "device_type": "Device type", "voltage_rating": "Rated voltage", "current_rating": "Rated current",
             "width": "Width [mm]", "height": "Height [mm]", "depth": "Depth [mm]", "ean": "EAN",
             # "section" has no name of its own in QElectroTech's list: both header lines must then say the same
             "cores": "Number of cores", "core_colors": "Core colors", "section": "section"}
    out = io.StringIO()
    w = csv.writer(out, delimiter=";", quoting=csv.QUOTE_ALL, lineterminator="\n")
    w.writerows([[shown.get(c, c.capitalize()) for c in columns], columns, *([p[c] for c in columns] for p in rows)])
    return "\ufeff" + out.getvalue()


# ---------------------------------------------------------------- writing

def style(styles):
    return ("line-style:%s;line-weight:%s;filling:%s;color:black"
            % ("dashed" if "dashed" in styles else "normal", "thin" if "thin" in styles else "normal",
               "black" if "filled" in styles else "none"))


def left_edge(s):
    """The leftmost point of what is drawn."""
    return min(x for kind, n, _, _ in s["shapes"] if kind != "text"
               for x in (n[0::2] if kind in ("line", "poly", "shape") else [n[0] - n[2]] if kind == "circle" else [n[0]]))


def extent(s):
    xs, ys = [], []
    for kind, n, words, _ in s["shapes"]:
        if kind in ("line", "poly", "shape"):
            xs += n[0::2]; ys += n[1::2]
        elif kind in ("rect", "arc"):
            xs += [n[0], n[0] + n[2]]; ys += [n[1], n[1] + n[3]]
        elif kind == "circle":
            xs += [n[0] - n[2], n[0] + n[2]]; ys += [n[1] - n[2], n[1] + n[2]]
    for p in s["pins"]:
        xs.append(p["x"]); ys.append(p["y"])
    grid = lambda v, up: (math.ceil if up else math.floor)(v / 10) * 10
    return grid(min(xs) - 3, False), grid(min(ys) - 3, False), grid(max(xs) + 3, True), grid(max(ys) + 3, True)


def font(size):
    return f"Liberation Sans,{num(size)},-1,5,50,0,0,0,0,0,Regular"


def elmt(s):
    x1, y1, x2, y2 = extent(s)
    link = s["link"].split()
    out = [f'<definition version="0.100.0" type="element" link_type="{link[0]}" width="{x2 - x1}" height="{y2 - y1}" '
           f'hotspot_x="{-x1}" hotspot_y="{-y1}">',
           f'    <uuid uuid="{uid("symbol", s["name"])}"/>', '    <names>']
    out += [f'        <name lang="{k}">{escape(v)}</name>' for k, v in sorted(s["names"].items())]
    out.append('    </names>')
    kinds = []
    if link[0] == "slave":
        kinds = [("type", link[1]), ("state", link[2]), ("number", str(s["poles"]))]
    elif link[0] == "master":
        kinds = [("type", link[1])] + ([("max_slaves", "-1")] if link[1] == "plc" else [])
    elif link[0] == "terminal":
        kinds = [("type", link[1]), ("function", "generic")]
    if kinds:
        out.append('    <kindInformations>')
        out += [f'        <kindInformation name="{k}">{v}</kindInformation>' for k, v in kinds]
        if s.get("ios"):
            out += ['        <plcMasterData rowHeight="9.00">', '            <breakPositions/>',
                    '            <columnWidths><column index="1" width="34.00"/><column index="2" width="110.00"/><column index="4" width="60.00"/></columnWidths>',
                    '            <columnVisibility><column index="0" visible="false"/><column index="1" visible="true"/><column index="2" visible="true"/><column index="3" visible="false"/><column index="4" visible="true"/></columnVisibility>',
                    '            <headerFont family="Liberation Sans" size="6" bold="true"/>', '            <cellFont family="Liberation Sans" size="6" bold="false"/>',
                    '            <plcIOs>']
            out += [f'                <plcIO type="{t}" address="{a}" functionText="" comment="" crossRef="" terminalCount="1"><terminal>{a}</terminal></plcIO>'
                    for t, a in s["ios"]]
            out += ['            </plcIOs>', '        </plcMasterData>']
        out.append('    </kindInformations>')
    out += [f'    <informations>{INFO}</informations>', '    <description>']
    for kind, n, words, styles in s["shapes"]:
        st = f'antialias="{"true" if kind in ("circle", "arc") else "false"}" style="{style(styles)}"'
        v = [num(x) for x in n]
        ends = 'end1="none" end2="none" length1="1.5" length2="1.5"'
        if kind == "line":
            out.append(f'        <line x1="{v[0]}" y1="{v[1]}" x2="{v[2]}" y2="{v[3]}" {ends} {st}/>')
        elif kind in ("poly", "shape"):
            points = " ".join(f'x{i // 2 + 1}="{v[i]}" y{i // 2 + 1}="{v[i + 1]}"' for i in range(0, len(v), 2))
            out.append(f'        <polygon {points} closed="{"true" if kind == "shape" else "false"}" {st}/>')
        elif kind == "rect":
            out.append(f'        <rect x="{v[0]}" y="{v[1]}" width="{v[2]}" height="{v[3]}" rx="0" ry="0" {st}/>')
        elif kind == "circle":
            out.append(f'        <ellipse x="{num(n[0] - n[2])}" y="{num(n[1] - n[2])}" width="{num(2 * n[2])}" height="{num(2 * n[2])}" {st}/>')
        elif kind == "arc":
            out.append(f'        <arc x="{v[0]}" y="{v[1]}" width="{v[2]}" height="{v[3]}" start="{v[4]}" angle="{v[5]}" {st}/>')
        elif kind == "text":
            out.append(f'        <text text={quoteattr(words)} x="{v[0]}" y="{v[1]}" rotation="0" font="{font(n[2])}" color="#000000"/>')

    z = 0
    def dynamic(key, x, y, size, align, info=None, composite=None, rotation=0, width=-1):
        nonlocal z
        z += 1
        source = "ElementInfo" if info else "CompositeText"
        out.append(f'        <dynamic_text x="{num(x)}" y="{num(y)}" z="{z}" text_width="{width}" Halignment="{align}" Valignment="AlignTop" '
                   f'frame="false" rotation="{rotation}" keep_visual_rotation="false" text_from="{source}" '
                   f'uuid="{uid("text", s["name"], key)}" font="{font(size)}">')
        out.append('            <text></text>')
        out.append(f'            <info_name>{info}</info_name>' if info else f'            <composite_text>{composite}</composite_text>')
        out.append('        </dynamic_text>')
    if "label" in s:
        dynamic("label", *s["label"], 9, "AlignRight", info="label")
    if "label_right" in s:
        dynamic("label", *s["label_right"], 9, "AlignLeft", info="label")
    if "label_up" in s:
        dynamic("label", *s["label_up"], 6, "AlignLeft", info="label", rotation=270)
    if "function" in s:
        dynamic("function", *s["function"], 7, "AlignRight", info="function")
    if "function_right" in s:
        dynamic("function", *s["function_right"], 7, "AlignLeft", info="function")
    if s.get("channel"):
        dynamic("address", -15 - s["shift"][0], -8 - s["shift"][1], 6, "AlignHCenter", composite="%{plc_address}", width=30)
        dynamic("channel", 17 - s["shift"][0], -10 - s["shift"][1], 6, "AlignLeft", composite="%{plc_function}")
    if s.get("ios"):
        out.append(f'        <plc_table x="{num(s["table_x"] - s["shift"][0])}" y="{num(-25 - s["shift"][1])}"/>')
    for i, p in enumerate(s["pins"]):
        show = ""
        if not p["hidden"]:
            # beside the wire, on its right, and always the terminal's own name: a device type can change it
            show = (f' show_name="true" label_x="2" label_y="{1 if p["side"] == "n" else -1}" label_font="{font(5)}" label_rotation="0" '
                    f'label_halign="1" label_valign="{32 if p["side"] == "n" else 64}"')
        out.append(f'        <terminal uuid="{uid("terminal", s["name"], i)}" name={quoteattr(p["name"])} x="{num(p["x"])}" y="{num(p["y"])}" '
                   f'orientation="{p["side"]}" type="{p["kind"]}"{show}/>')
    out += ['    </description>', '</definition>', '']
    return "\n".join(out)


def location(s):
    return f"{LOCATION}{s['folder']}/{s['name']}.elmt"


def qetdt(t, syms):
    info = [("description", t["text"])] + ([("connector", t["connector"])] if "connector" in t else [])
    out = ['<?xml version="1.0" encoding="UTF-8"?>', f'<devicetype name={quoteattr(t["name"])} version="1">',
           '    <names>', f'        <name lang="en">{escape(t["text"])}</name>', '    </names>', '    <informations>']
    out += [f'        <information name="{k}">{escape(v)}</information>' for k, v in info]
    out += ['    </informations>', '    <parts>']
    def part_xml(ways):
        first = syms[ways[0][0]]["link"].split()
        role = first[0]
        kind = first[1] if role in ("slave", "master") else role
        states = [syms[n]["link"].split()[2] if role == "slave" else "" for n, _ in ways]
        attr = f' kind="{kind}" role="{role}"' + (f' state="{states[0]}"' if len(ways) == 1 and states[0] else "")
        out.append(f'        <part{attr}>')
        for (n, pins), state in zip(ways, states):
            st = f' state="{state}"' if len(ways) > 1 and state else ""
            out.append(f'            <symbol location="{location(syms[n])}" pins={quoteattr(pins)}{st}/>')
        out.append('        </part>')
    for part in t["part"]:
        if "box" in part:
            part_xml([(part["box"], " ".join(p["name"] for p in syms[part["box"]]["pins"]))])
        else:
            # Always the pin names, the symbol's own if the type gives none: with them QElectroTech
            # still knows the symbol on a computer where this library is not installed
            part_xml([(w["symbol"], w.get("pins") or " ".join(p["name"] for p in syms[w["symbol"]]["pins"])) for w in ways_of(part)])
        for channel, _ in syms[part.get("box") or ways_of(part)[0]["symbol"]].get("ios", []):  # a PLC box brings its channels
            part_xml([("plc_input" if channel == "entree_digitale" else "plc_output", "1")])
    out += ['    </parts>', '</devicetype>', '']
    return "\n".join(out)


# ---------------------------------------------------------------- the page

def svg(s, pins=None, scale=1.5):
    x1, y1, x2, y2 = extent(s)
    parts = []
    for kind, n, words, st in s["shapes"]:
        a = f'fill="{"currentColor" if "filled" in st else "none"}" stroke-width="{0.6 if "thin" in st else 1.1}"' + (' stroke-dasharray="3 2"' if "dashed" in st else "")
        if kind == "line": parts.append(f'<line x1="{n[0]}" y1="{n[1]}" x2="{n[2]}" y2="{n[3]}" {a}/>')
        elif kind in ("poly", "shape"):
            pts = " ".join(f"{n[i]},{n[i + 1]}" for i in range(0, len(n), 2))
            parts.append(f'<{"polygon" if kind == "shape" else "polyline"} points="{pts}" {a}/>')
        elif kind == "rect": parts.append(f'<rect x="{n[0]}" y="{n[1]}" width="{n[2]}" height="{n[3]}" {a}/>')
        elif kind == "circle": parts.append(f'<circle cx="{n[0]}" cy="{n[1]}" r="{n[2]}" {a}/>')
        elif kind == "arc":
            cx, cy, rx, ry = n[0] + n[2] / 2, n[1] + n[3] / 2, n[2] / 2, n[3] / 2
            p = [(cx + rx * math.cos(math.radians(d)), cy - ry * math.sin(math.radians(d))) for d in (n[4], n[4] + n[5])]
            parts.append(f'<path d="M{p[0][0]:.2f} {p[0][1]:.2f}A{rx} {ry} 0 {int(n[5] > 180)} 0 {p[1][0]:.2f} {p[1][1]:.2f}" {a}/>')
        elif kind == "text": parts.append(f'<text x="{n[0]}" y="{n[1]}" font-size="{n[2] * 1.3}" fill="currentColor" stroke="none">{escape(words)}</text>')
    names = pins or [p["name"] for p in s["pins"]]
    for p, name in zip(s["pins"], names):
        if not p["hidden"]:
            parts.append(f'<text x="{p["x"] + 2}" y="{p["y"] + (7 if p["side"] == "n" else -2)}" font-size="6.5" fill="currentColor" stroke="none">{escape(name)}</text>')
    w, h = x2 - x1 + 14, y2 - y1
    return f'<svg viewBox="{x1} {y1} {w} {h}" width="{w * scale:.0f}" height="{h * scale:.0f}" stroke="currentColor" role="img" aria-label={quoteattr(s["names"]["en"])}>{"".join(parts)}</svg>'


def page(syms, types, all_syms=None):
    all_syms = all_syms or syms
    used = {}
    for t in types:
        for part in t["part"]:
            for w in ways_of(part):
                used.setdefault(w.get("symbol") or w["box"], set()).add(t["name"])
    out = ['<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>QET device library</title>',
           '<style>body{font:15px/1.45 system-ui,sans-serif;margin:2rem auto;max-width:70rem;padding:0 1rem;color:#1c2126;background:#fff}'
           'h1{font-size:1.6rem}h2{margin-top:2.5rem}.t{border-top:1px solid #ccd2d8;padding:.8rem 0}.t h3{margin:0;font-size:1rem}.t p{margin:.1rem 0;color:#56606a}'
           '.row{display:flex;flex-wrap:wrap;gap:1.8rem;align-items:flex-end}figure{margin:.4rem 0;text-align:center}figcaption{font-size:.78rem;color:#56606a;max-width:11rem}'
           '@media(prefers-color-scheme:dark){body{background:#15181b;color:#e4e8eb}.t p,figcaption{color:#a3adb6}.t{border-color:#3a4249}}</style>',
           f'<h1>QET device library</h1><p>{len(types)} device types drawn with {len(syms)} symbols. {sum(t["checked"] for t in types)} of {len(types)} types have pin names a person has checked.</p>']
    out.append('<h2>Symbols</h2><div class="row">')
    for number, (n, s) in enumerate(syms.items(), 1):
        who = len(used.get(n, ()))
        out.append(f'<figure>{svg(s, scale=min(2.4, 1000 / (extent(s)[2] - extent(s)[0] + 14)))}<figcaption><b>{number}. {escape(s["names"]["en"])}</b><br>{f"used by {who} device type(s)" if who else escape(s.get("standalone", ""))}</figcaption></figure>')
    out.append('</div><h2>Device types</h2>')
    for t in types:
        out.append(f'<div class="t"><h3>{escape(t["name"])}</h3><p>{escape(t["text"])}. {"Checked" if t["checked"] else "Not checked yet"}: {escape(t["source"])}</p><div class="row">')
        for part in t["part"]:
            ways = [f'<figure>{svg(all_syms[w.get("symbol") or w["box"]], w.get("pins", "").split() or None)}</figure>' for w in ways_of(part)]
            out.append(" or ".join(ways))
        out.append('</div></div>')
    out.append('</html>')
    return "\n".join(out)


def letters(syms):
    """QElectroTech's qet_labels.xml, for the root of the company collection."""
    out = ['<?xml version="1.0" encoding="utf-8"?>', "<labels>", f'  <category name="{COLLECTION}">']
    for folder in FOLDERS:
        out.append(f'    <category name="{folder}">')
        for name in sorted(s["name"] for s in syms.values() if s["folder"] == folder):
            for letter, patterns in SYMBOL_LETTERS.get(folder, {}).items():
                if any(fnmatch.fnmatchcase(name, p) for p in patterns.split()):
                    out.append(f'      <category name="{name}.elmt"><prefix>{letter}</prefix></category>')
                    break
        if LETTERS.get(folder): out.append(f"      <prefix>{LETTERS[folder]}</prefix>")
        out.append("    </category>")
    return "\n".join(out + ["  </category>", "</labels>", ""])


def build():
    syms, types = library()
    shutil.rmtree(OUT, ignore_errors=True)
    base = OUT / "elements" / COLLECTION
    def directory(path, name):
        path.mkdir(parents=True, exist_ok=True)
        (path / "qet_directory").write_text(f'<qet-directory>\n    <names>\n        <name lang="en">{escape(name)}</name>\n    </names>\n</qet-directory>\n', encoding="utf-8")
    directory(base, "QET device library")
    for s in syms.values():
        if not (base / s["folder"]).exists():
            directory(base / s["folder"], FOLDERS[s["folder"]])
        (base / s["folder"] / (s["name"] + ".elmt")).write_text(elmt(s), encoding="utf-8")
    (OUT / "elements" / "qet_labels.xml").write_text(letters(syms), encoding="utf-8")
    (OUT / "devicetypes").mkdir()
    for t in types:
        (OUT / "devicetypes" / (re.sub(r'[/\\:*?"<>|]', "_", t["name"]) + ".qetdt")).write_text(qetdt(t, syms), encoding="utf-8")
    (OUT / "index.html").write_text(page(syms, types), encoding="utf-8")
    # What a person still has to check: the open types, and the symbols only they use
    waiting = [t for t in types if not t["checked"]]
    of = lambda ts: {w.get("symbol") or w["box"] for t in ts for p in t["part"] for w in ways_of(p)}
    fresh = of(waiting) - of(t for t in types if t["checked"])
    (OUT / "to-check.html").write_text(page({n: s for n, s in syms.items() if n in fresh}, waiting, syms), encoding="utf-8")
    rows = parts()
    if rows: (OUT / "qet_material_list.csv").write_text(material_list(rows), encoding="utf-8")
    print(f"{len(types)} device types, {len(syms)} symbols, {len(rows)} parts -> {OUT}")


# ---------------------------------------------------------------- the rules

def rules(syms, types, makers):
    bad = []
    used = set()
    names = set()
    for t in types:
        if t["name"] in names: bad.append(f"type {t['name']}: the name is used twice")
        names.add(t["name"])
        if not t.get("source"): bad.append(f"type {t['name']}: no source for its pin names")
        seen = []
        for part in t["part"]:
            ways = ways_of(part)
            for w in ways:
                n = w.get("symbol") or w["box"]
                if n not in syms:
                    bad.append(f"type {t['name']}: there is no symbol {n}"); continue
                used.add(n)
                pins = w.get("pins", "").split()
                if pins and len(pins) != len(syms[n]["pins"]):
                    bad.append(f"type {t['name']}: {len(pins)} pin names for the {len(syms[n]['pins'])} terminals of {n}")
            roles = {syms[w.get("symbol") or w["box"]]["link"].split()[0] for w in ways if (w.get("symbol") or w["box"]) in syms}
            if len(roles) > 1: bad.append(f"type {t['name']}: the ways to draw a part are of different kinds {sorted(roles)}")
            seen += ways[0].get("pins", "").split() or ([p["name"] for p in syms[ways[0]["box"]]["pins"]] + ways[0].get("inputs", "").split() + ways[0].get("outputs", "").split() if "box" in ways[0] else [])
        for p in sorted({p for p in seen if seen.count(p) > 1}):
            bad.append(f"type {t['name']}: pin {p} is there twice")
        links = [syms[(ways_of(p)[0]).get("symbol") or ways_of(p)[0]["box"]]["link"].split()[0] for p in t["part"]]
        if "slave" in links and links[0] != "master": bad.append(f"type {t['name']}: has contacts, but its first part is not a master")
    drawings, shown = {}, {}
    for n, s in syms.items():
        where = f"symbol {n}"
        for p in s["pins"]:
            if p["x"] % 10 or p["y"] % 10: bad.append(f"{where}: terminal {p['name']} is off the grid ({p['x']}, {p['y']})")
        words = re.findall(r"[a-z0-9]+", " ".join([n, *s["names"].values(), *(w for k, _, w, _ in s["shapes"] if k == "text")]).lower())
        for m in makers & set(words): bad.append(f"{where}: carries a maker's name ({m})")
        pin_like = [w for k, _, w, _ in s["shapes"] if k == "text" and re.fullmatch(r"[A-Z]{0,2}\d{1,2}", w)]
        if pin_like: bad.append(f"{where}: a pin name is drawn as fixed text ({', '.join(pin_like)})")
        key = repr((sorted(map(repr, s["shapes"])), s["link"], [(p["x"], p["y"], p["hidden"]) for p in s["pins"]]))
        if key in drawings: bad.append(f"{where}: the same drawing as {drawings[key]}")
        drawings[key] = n
        if n not in used and not s.get("standalone"): bad.append(f"{where}: no device type needs it")
        name = s["names"].get("en")
        if not name: bad.append(f"{where}: no English name")
        elif name in shown: bad.append(f"{where}: the same name as {shown[name]}")
        shown[name] = n
        count = re.search(r"(\d+) (?:supply )?terminals", name or "")
        if s["folder"] == "boxes" and count and int(count[1]) != len(s["pins"]):
            bad.append(f"{where}: its name says {count[1]} terminals, it has {len(s['pins'])}")
    return bad


def expected(syms, types):
    """What QElectroTech must end up with: for each type, part and way, the drawing and "pin x y" of every terminal."""
    out = {}
    for t in types:
        parts = []
        for part in t["part"]:
            ways = []
            for w in ways_of(part):
                s = syms[w.get("symbol") or w["box"]]
                names = w.get("pins", "").split() or [p["name"] for p in s["pins"]]
                ways.append({"drawing": s["names"]["en"], "pins": sorted(f"{n} {num(p['x'])} {num(p['y'])}" for n, p in zip(names, s["pins"]))})
            parts.append(ways)
        out[t["name"]] = parts
    return out


def makers():
    return set((ROOT / "tools" / "makers.txt").read_text(encoding="utf-8").split())


def check(a):
    syms, types = library()
    bad = rules(syms, types, makers())
    rows, seen = parts(), set()
    for p in rows:
        where = f"part {p['manufacturer']} {p['manufacturer_reference']}"
        bad += [f"{where}: {b}" for b in part_problems(p, {t["name"] for t in types})]
        if part_key(p) in seen: bad.append(f"{where}: is there twice")
        seen.add(part_key(p))
    for b in bad: print("PROBLEM", b)
    unchecked = sum(not t["checked"] for t in types)
    print(f"library rules: {len(types)} types, {len(syms)} symbols, {len(rows)} parts, {len(bad)} problem(s); {unchecked} type(s) with pin names no person has checked")
    status = bool(bad)
    if a.qet_source:
        r = subprocess.run([sys.executable, str(Path(a.qet_source) / "tools/elmt_schema/check_elmt.py"), "--warnings", str(OUT / "elements")])
        print("QElectroTech's symbol schema:", "passed" if r.returncode == 0 else "FAILED"); status |= r.returncode != 0
    if a.qet:
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        r = subprocess.run([a.qet, "--check-elements", str(OUT / "elements"), "--grid"], env=env, capture_output=True, text=True)
        print(r.stdout[-3000:], r.stderr[-500:] if r.returncode else "", sep="")
        status |= r.returncode != 0
    return int(status)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["build", "check"])
    ap.add_argument("--qet-source"); ap.add_argument("--qet")
    a = ap.parse_args()
    if a.command == "build": build(); return 0
    return check(a)


if __name__ == "__main__":
    sys.exit(main())
