#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compile probe.cpp against a QElectroTech build folder: takes the commands of one of its own tests.

    python3 test/build_probe.py <build folder> <output binary>
"""
import re, shlex, subprocess, sys
from pathlib import Path

build, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
here = Path(__file__).resolve().parent
TEST = "tst_devicetypeassign"
lines = subprocess.run(["ninja", "-t", "commands", TEST], cwd=build, capture_output=True, text=True, check=True).stdout.splitlines()
compile_line = next(l for l in lines if l.endswith(f"{TEST}.cpp") and " -c " in l)
link_line = next(l for l in lines if f"-o tests/qttest/{TEST}" in l and " -c " not in l)
work = out.parent; work.mkdir(parents=True, exist_ok=True)
qt = re.search(r"(/\S+)/include/QtCore", compile_line).group(1)
subprocess.run([f"{qt}/libexec/moc", str(here / "probe.cpp"), "-o", str(work / "probe.moc")], check=True)
words = shlex.split(compile_line)
for flag in ("-MD", "-gsplit-dwarf"):
    if flag in words: words.remove(flag)
for flag in ("-MT", "-MF"):
    if flag in words:
        i = words.index(flag); del words[i:i + 2]
words[words.index("-o") + 1] = str(work / "probe.o")
words[words.index("-c") + 1] = str(here / "probe.cpp")
subprocess.run(words + [f"-I{work}"], cwd=build, check=True)
link = link_line.removeprefix(": && ").removesuffix(" && :")
words, done = [], False
for w in shlex.split(link):
    if TEST in w and w.endswith(".o"):
        if not done: words.append(str(work / "probe.o")); done = True
        continue
    words.append(w)
words[words.index("-o") + 1] = str(out)
subprocess.run(words, cwd=build, check=True)
print("built", out)
