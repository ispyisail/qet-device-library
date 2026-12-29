#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Draw with QElectroTech and check the result.

    python3 test/run.py --build <QElectroTech build folder> --probe <binary from build_probe.py> --out <folder> [every_part] [pump_station]
"""
import argparse, json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import qetlib

ap = argparse.ArgumentParser()
ap.add_argument("--build", required=True); ap.add_argument("--probe", required=True); ap.add_argument("--out", required=True)
ap.add_argument("tests", nargs="*", default=["every_part", "pump_station"])
a = ap.parse_args()
out = Path(a.out).resolve(); (out / "home").mkdir(parents=True, exist_ok=True)
# A home of its own: the user's settings and collections are neither read nor changed
env = dict(os.environ, HOME=str(out / "home"), XDG_CONFIG_HOME=str(out / "home/cfg"), XDG_DATA_HOME=str(out / "home/data"),
           QT_QPA_PLATFORM="offscreen", QET_ENABLE_SCRIPTING="1")
qet = str(Path(a.build) / "qelectrotech")
status = 0
for test in a.tests:
    project = out / f"{test}.qet"
    script = out / f"{test}.js"
    script.write_text(f"var OUT = {json.dumps(str(project))}, EXPECT = {json.dumps(qetlib.expected(*qetlib.library()))};\n"
                      + (ROOT / "test" / f"{test}.js").read_text(encoding="utf-8"), encoding="utf-8")
    r = subprocess.run([a.probe, str(ROOT / "build/devicetypes"), str(ROOT / "build/elements"), str(script), str(ROOT / "test/empty.qet")],
                       env=env, capture_output=True, text=True, timeout=120)
    said = [l for l in (r.stdout + r.stderr).splitlines() if l.startswith(("lib:", "script", "qet.")) or "qet.add" in l or "qet.link" in l]
    print(f"== {test}:", "drawn" if r.returncode == 0 else f"FAILED ({r.returncode})", "|", r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "")
    for l in said: print("  ", l)
    status |= r.returncode != 0
    if not project.exists(): status = 1; continue
    # From here plain QElectroTech, reading the saved file
    for flag, name in (("--check-device-types", "types.csv"), ("--export-links", "links.csv"), ("--export-nets", "nets.json"), ("--export-bom", "bom.csv")):
        c = subprocess.run([qet, flag, str(project), str(out / f"{test}-{name}")], env=env, capture_output=True, text=True, timeout=120)
        if flag == "--check-device-types":
            print("  ", next((l for l in c.stdout.splitlines() if l.startswith("Checked")), c.stdout[-300:]))
        elif c.returncode: print("  ", flag, "exit", c.returncode, c.stderr[-200:]); status = 1
    want = ROOT / "test" / f"{test}.nets"
    if want.exists():
        got = [{f"{t['element']}/{t['terminal']}" for t in n["terminals"] if t["element"].startswith("-")}
               for n in json.loads((out / f"{test}-nets.json").read_text(encoding="utf-8"))["list"]]
        lines = [l.split() for l in want.read_text(encoding="utf-8").splitlines() if l and l[0] != "#"]
        wrong = [l for l in lines if set(l) not in got]
        for l in wrong: print("   circuit: not joined exactly:", " ".join(l))
        print(f"   circuit: {len(lines) - len(wrong)} of {len(lines)} nets as intended")
        status |= bool(wrong)
    subprocess.run([qet, "--export-png", str(project), str(out / f"{test}-png"), "--show-terminals"], env=env, capture_output=True, text=True, timeout=120)
sys.exit(status)
