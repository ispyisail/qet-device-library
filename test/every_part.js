// SPDX-License-Identifier: GPL-2.0-or-later
// QElectroTech places every part of every type, in every way it may be drawn. Each symbol must
// be the right drawing, with the type's pin name at the right place. EXPECT comes from the tables.
var placed = 0, n = 0;
function expect(what, sheet, uuid, want) {
    if (!uuid) return;
    placed++;
    var got = lib.terminals(sheet, uuid).join(", "), pins = want.pins.slice().sort().join(", ");
    if (got !== pins) lib.problem(what + ": pins are " + got + ", not " + pins);
    if (lib.drawing(sheet, uuid) !== want.drawing) lib.problem(what + ": drawn as " + lib.drawing(sheet, uuid) + ", not " + want.drawing);
}
// How far the first symbol reaches to the right
function wide(want) { return Math.max(...want.pins.map(p => +p.split(" ")[1])); }
Object.keys(EXPECT).forEach(type => {
    var parts = EXPECT[type], most = Math.max(...parts.map(ways => ways.length));
    for (var way = 0; way < most; way++) {
        n++;
        var at = (n - 1) % 12, sheet = (n - 1 - at) / 12;            // twelve devices on a sheet
        if (sheet && !at) qet.addFolio();
        var y = 60 + Math.floor(at / 2) * 115, x = 140 + (at % 2) * 740;
        var head = lib.head(sheet, type, "-D" + n, x, y);
        expect(type + " part 1", sheet, head, parts[0][0]);
        for (var p = 1; p < parts.length; p++) {
            var w = Math.min(way, parts[p].length - 1);
            expect(type + " part " + (p + 1) + " way " + (w + 1), sheet, lib.part(sheet, head, p, w, sheet, x + p * 95 + wide(parts[0][0]), y), parts[p][w]);
        }
    }
});
lib.print(Object.keys(EXPECT).length + " types, " + n + " devices, " + placed + " symbols placed");
qet.save(OUT);
