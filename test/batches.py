#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test tools/batch.py with made-up batches, in a temporary copy of the library: python3 test/batches.py"""
import shutil, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
wrong = 0


def ok(what, true, more=""):
    global wrong
    wrong += not true
    print("ok    " if true else "FAILED", what, "" if true else more)


with tempfile.TemporaryDirectory() as tmp:
    lib = Path(tmp) / "lib"
    shutil.copytree(HERE, lib, ignore=shutil.ignore_patterns(".git", "build", "inbox", "review", "parts", "__pycache__", "pump-station"))
    inbox, review = lib / "inbox", lib / "review"
    inbox.mkdir()

    def tool(*args, script="batch.py"):
        r = subprocess.run([sys.executable, str(lib / "tools" / script), *args], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    # Parts: as QElectroTech writes its list (two header lines, semicolons), with one of every fault
    (inbox / "made up.csv").write_text("\ufeff" + "\n".join([
        '"Manufacturer";"Order number";"Textual description";"Device type";"EAN";"Width [mm]";"Unit price";"Source"',
        '"manufacturer";"manufacturer_reference";"description";"device_type";"ean";"width";"unit_price";"source"',
        '"Testmaker";"T-100";"Contactor; 9 A";"CONTACTOR-3P-1NO";"4006381333931";"45";"12.50";"made up"',
        '"Testmaker";"T-200";"Uses a type of the same delivery";"TEST-RELAY";"";"";"";"made up"',
        '"Testmaker";"T 100";"The same number, spaced";"";"";"";"";"made up"',
        '"Testmaker";"T-300";"Unknown type";"NO-SUCH-TYPE";"";"";"";"made up"',
        '"Testmaker";"T-400";"Wrong EAN";"";"4006381333932";"";"";"made up"',
        '"Testmaker";"T-500";"Wrong width";"";"";"4,5 cm";"";"made up"',
        '"Testmaker";"T-600";"No source";"";"";"";"";""',
        '"Testmaker";"";"No number";"";"";"";"";"made up"']), encoding="utf-8")
    head = 'text = "Made up"\nsource = "made up"\nchecked = true\n'
    (inbox / "made up types.toml").write_text(
        f'[[type]]\nname = "TEST-RELAY"\n{head}part = [ {{ symbol = "coil", pins = "A1 A2" }}, {{ symbol = "contact_no", pins = "13 14" }} ]\n\n'
        f'[[type]]\nname = "RELAY-1CO"\n{head}part = [ {{ symbol = "coil", pins = "A1 A2" }} ]\n\n'
        f'[[type]]\nname = "TEST-TWICE"\n{head}part = [ {{ symbol = "coil", pins = "A1 A2" }}, {{ symbol = "contact_no", pins = "13 A1" }} ]\n\n'
        f'[[type]]\nname = "TEST-DRAWING"\n{head}part = [ {{ symbol = "no_such_symbol", pins = "1 2" }} ]\n\n'
        f'[[type]]\nname = "TEST-BROKEN\n{head}\n'
        f'[[type]]\nname = "TEST-BOX"\n{head}part = [ {{ box = "safety_relay_2ch", name = "Other", title = "OTHER", top = "1", bottom = "2" }} ]\n', encoding="utf-8")
    with open(inbox / "made up types.toml", "a", encoding="utf-8") as h:
        h.write(f'\n[[type]]\nname = "TEST-REUSE"\n{head}part = [ {{ symbol = "safety_relay_2ch", pins = "A1 S11 S12 S33 S21 S22 S34 A2" }} ]\n\n'
                f'[[type]]\nname = "TEST-REUSE-SHORT"\n{head}part = [ {{ symbol = "safety_relay_2ch", pins = "A1 A2" }} ]\n\n'
                f'[[type]]\nname = "TEST-OWN-BOX"\n{head}part = [ {{ box = "made_up_half", name = "Made-up box, 2 terminals", title = "HALF", top = "1", bottom = "2" }}, {{ symbol = "made_up_half", pins = "3 4" }} ]\n')
    (inbox / "empty.csv").write_text("", encoding="utf-8")
    code, said = tool("run")
    ok("a file that cannot be read is refused and stays", code == 1 and (inbox / "empty.csv").exists() and "empty.csv: refused" in said, said)
    (inbox / "empty.csv").unlink()
    ok("the other files are done all the same", not list(inbox.iterdir()), said)
    held = (review / "made-up/held.csv").read_text(encoding="utf-8")
    good = (review / "made-up/parts.csv").read_text(encoding="utf-8")
    ok("two good parts wait", "2 part(s) to check, 6 held" in said and good.count("Testmaker") == 2, said)
    for reason in ("already there with another", "no device type NO-SUCH-TYPE", "EAN is not valid", "width is not a number", "no source", "no order number"):
        ok(f"held: {reason}", reason in held, held)
    (inbox / "cables.csv").write_text("\n".join(["manufacturer,order number,description,number of cores,core colors,section,source",
        "Testmaker,C-1,Good cable,3,BN|BU|GNYE,1.5 mm²,made up", "Testmaker,C-2,Wrong colour,2,BN|MAUVE,1.5 mm²,made up",
        "Testmaker,C-3,Wrong count,3,BN|BU,1.5 mm²,made up", "Testmaker,C-4,Wrong cores,three,,1.5 mm²,made up"]), encoding="utf-8")
    said_cables = tool("run")[1]; held_cables = (review / "cables/held.csv").read_text(encoding="utf-8")
    ok("a good cable waits", "1 part(s) to check, 3 held" in said_cables, said_cables)
    for reason in ("not a colour code QElectroTech knows: MAUVE", "2 core colours for 3 cores", "cores is not a whole number"):
        ok(f"held: {reason}", reason in held_cables, held_cables)
    ok("the price is left out, and said so", "12.50" not in good + held and "columns not taken: unit_price" in said, said)
    types = (review / "made-up-types/types.toml").read_text(encoding="utf-8")
    held = (review / "made-up-types/held.toml").read_text(encoding="utf-8")
    ok("three good types wait, unchecked whatever the file says", types.count("[[type]]") == 3 and "checked = false" in types and "checked = true" not in types, types)
    for reason in ("already has a type with this name", "pin A1 is there twice", "needs a new drawing", "cannot be read", "already there with other contents"):
        ok(f"held: {reason}", reason in held, held)
    ok("a box that is there is used again with other pins, if their number is right", "TEST-REUSE\"" in types and "TEST-REUSE-SHORT" in held, types + held)
    ok("a type can use its own new box twice", "TEST-OWN-BOX" in types and "TEST-OWN-BOX" not in held, held)
    ok("there are pages to look at", (review / "made-up/parts.html").exists() and (review / "made-up-types/types.html").exists())
    ok("nothing is in the library yet", not (lib / "parts").exists() and "made-up" not in " ".join(p.name for p in (lib / "types").iterdir()))

    code, said = tool("accept", "made-up")
    ok("a part cannot come before its type", code != 0 and "nothing accepted" in said and not (lib / "parts").exists(), said)
    ok("a wrong name in --skip is refused", tool("accept", "made-up", "--skip", "T-999")[0] != 0)
    ok("a part is accepted alone", tool("accept", "made-up", "--only", "T-100")[0] == 0 and "T-200" in (review / "made-up/parts.csv").read_text(encoding="utf-8"))
    ok("the type is accepted, as checked", tool("accept", "made-up-types")[0] == 0 and "checked = true" in (lib / "types/made-up-types.toml").read_text(encoding="utf-8"))
    ok("then the part that needs it", tool("accept", "made-up")[0] == 0 and (lib / "parts/made-up.csv").read_text(encoding="utf-8").count("Testmaker") == 2)
    tool("build", script="qetlib.py"); code, said = tool("check", script="qetlib.py")
    ok("the library builds and keeps its rules", code == 0 and "2 parts, 0 problem(s)" in said, said)
    lines = (lib / "build/qet_material_list.csv").read_text(encoding="utf-8").splitlines()
    ok("QElectroTech's list has two header lines and the parts", len(lines) == 4 and '"Contactor; 9 A"' in lines[2], lines)

    # The loop: a file dropped in while it runs, and a bad one named once
    loop = subprocess.Popen([sys.executable, str(lib / "tools/batch.py"), "run", "--watch", "1"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (inbox / "bad.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (inbox / "later.csv").write_text("manufacturer,order number,description,source\nTestmaker,T-700,Later,made up\nTestmaker,T-100,Contactor; 9 A,made up\n", encoding="utf-8")
    end = time.time() + 15
    while time.time() < end and not (review / "later/original.csv").exists(): time.sleep(0.2)
    time.sleep(2.5); alive = loop.poll() is None
    loop.terminate(); said = loop.communicate()[0]
    ok("the loop takes a new file and keeps running", alive and (review / "later/parts.csv").exists(), said)
    ok("the loop names a bad file once", said.count("bad.csv: refused") == 1, said)
print("all passed" if not wrong else f"{wrong} FAILED")
sys.exit(bool(wrong))
