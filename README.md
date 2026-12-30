# qet-device-library

A symbol and device type library for [QElectroTech](https://qelectrotech.org).

Few symbols, many device types. A symbol is only a drawing. A device type is a table: which
symbols a device has and what its pins are called. A new device normally needs no new drawing.

- `types/`: the device types. Start here.
- `symbols/`: the drawings.
- `parts/`: real products, each with its order number and device type. The build makes one parts list of them for
  QElectroTech, `build/qet_material_list.csv`.
- `tools/qetlib.py`: `build` writes QElectroTech's files to `build/`, `check` tests the rules.
- `test/`: QElectroTech places every part of every type, then draws a pump station from them.

## Install
You need Python 3.11 or later, and a QElectroTech built from its `master` of 29 December 2026 or later (merge
[8da0188](https://github.com/qelectrotech/qelectrotech-source-mirror/commit/8da0188c7)). Release 0.100 is too old. Close
QElectroTech, then, in this folder on Linux:

    python3 tools/qetlib.py build
    mkdir -p ~/.local/share/QElectroTech/QElectroTech/elements-company ~/.config/QElectroTech/QElectroTech/devicetypes
    cp -r build/elements/. ~/.local/share/QElectroTech/QElectroTech/elements-company/
    cp build/devicetypes/*.qetdt ~/.config/QElectroTech/QElectroTech/devicetypes/

This also installs `qet_labels.xml`, the letters QElectroTech starts its proposed labels with: Q1, K1, S1. If your company
collection already has a file of that name, the copy replaces it: keep yours aside and copy the `qet_device_library`
category into it. QElectroTech's `master` of 31 December 2026 reads the letters of the folders; those of single symbols,
such as P for lamps, need a change that is not in it yet.

The symbols are then in QElectroTech under Company collection > QET device library.

To use a device:
1. Place its first symbol and open its properties. Type its label (Information tab) and its device type (Parts tab).
2. Press "Set this symbol from the device type...", choose the first line, and press Apply if the window stays open.
3. Show the Device Navigator (Settings > Display > Device Navigator). It lists the other parts of the device as free;
   double-click one, then click on the sheet to place it.

The names of the device types are in `types/`, for example `SAFETY-PNOZ-X3P`.

To choose real products from the parts list, tell QElectroTech once where it is: Settings > Configure QElectroTech >
General > Collections, "Materials list file", Browse, `build/qet_material_list.csv` in this folder, OK. QElectroTech uses
one list at a time, so this takes the place of a list you already use.

To use a part, open the properties of the device's first symbol, Parts tab, "Choose from materials list...". Search for
the order number, choose the part and press Apply. It fills in the order number, the ratings and the device type; then
go on with step 2 above. Do not add your own parts to that file: the next build overwrites it. See "Add a batch".

Cables are in the same list, with the number of cores, the core colours (IEC 60757 codes, such as `BN|BU|GNYE`) and the
section. They have no device type and no symbol: QElectroTech draws a cable across the wires. For it to offer them, also
tick "Use the materials list file for cable types" on the same Collections page.

## Rules
1. No symbol carries a maker's name.
2. An odd device gets a box made from its table, not a drawing.
3. Every type names the source of its pin names.
4. `checked = false` until a person has confirmed the pin names. Do not build from unchecked types.

## Add a batch
Put parts (`.csv`) or device types (`.toml`, written as in `types/`) in `inbox/`, then:

    python3 tools/batch.py run              # or: run --watch 10, to keep looking every 10 seconds
    python3 tools/batch.py list
    python3 tools/batch.py accept <batch>   # only after a person has compared it with the source

A part needs a manufacturer, an order number, a description and a source; device type, ratings, size, EAN and, for a
cable, cores, core colours and section are optional. Column names may be those QElectroTech shows. Prices, suppliers and stock numbers are left out. What passes
waits in `review/<batch>/` with a page to look at; what does not is held there with the reason. `inbox/` and `review/`
stay on your computer.

To send your additions or corrections to this library, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Test
    python3 tools/qetlib.py build && python3 tools/qetlib.py check
    python3 test/batches.py
    python3 test/build_probe.py <QElectroTech build folder> <probe>
    python3 test/run.py --build <QElectroTech build folder> --probe <probe> --out <folder>

## Contact tables

In the project's cross-reference settings, put the tables of the coils at the bottom of the sheet. Relay, drive
and soft starter boxes follow the same setting. Under the label (QElectroTech's own choice when nothing is set) the
table lies over the coil, the box or the wire next to it. The labels of breakers, overloads and switches with extra
contacts stand further left, so their tables fit under the label.

## Licence
The same as QElectroTech's:

- Symbols, device types and parts (`symbols/`, `types/`, `parts/`, and the files built from them): the terms of
  QElectroTech's own symbol collection, in `ELEMENTS.LICENSE`. Free to use in any drawing;
  CC BY 3.0 when passed on outside a drawing.
- Programs (`tools/`, `test/`): GNU GPL, version 2 or later, in `LICENSE`.
