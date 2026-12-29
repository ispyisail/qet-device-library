# QElectroTech symbol and device type library (pilot)

Few symbols, many device types. A symbol is only a drawing. A device type is a table: which
symbols a device has and what its pins are called. A new device normally needs no new drawing.

- `types/`: the device types. Start here.
- `symbols/`: the drawings.
- `tools/qetlib.py`: `build` writes QElectroTech's files to `build/`, `check` tests the rules.
- `test/`: QElectroTech places every part of every type, then draws a pump station from them.

## Rules
1. No symbol carries a maker's name.
2. An odd device gets a box made from its table, not a drawing.
3. Every type names the source of its pin names.
4. `checked = false` until a person has confirmed the pin names. Do not build from unchecked types.

## Test
    python3 tools/qetlib.py build && python3 tools/qetlib.py check
    python3 test/build_probe.py <QElectroTech build folder> <probe>
    python3 test/run.py --build <QElectroTech build folder> --probe <probe> --out <folder>

The pilot needs two QElectroTech fixes:
[#2341](https://github.com/qelectrotech/qelectrotech-source-mirror/pull/2341) (some symbols got another
symbol's drawing) and [#2342](https://github.com/qelectrotech/qelectrotech-source-mirror/pull/2342)
(a symbol whose pins already match did not take its type).

## Contact tables

In the project's cross-reference settings, put the tables of the coils at the bottom of the sheet. Relay, drive
and soft starter boxes follow the same setting. Under the label
(QElectroTech's own choice when nothing is set) the table lies over the coil, the box or the wire next to it. The labels of
breakers, overloads and switches with extra contacts stand further left, so their tables fit under the label.

## Licence
The same as QElectroTech's:

- Symbols and device types (`symbols/`, `types/`, and the files built from them): the terms of
  QElectroTech's own symbol collection, in `ELEMENTS.LICENSE`. Free to use in any drawing;
  CC BY 3.0 when passed on outside a drawing.
- Programs (`tools/`, `test/`): GNU GPL, version 2 or later, in `LICENSE`.
