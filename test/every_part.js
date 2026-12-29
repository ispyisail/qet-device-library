// SPDX-License-Identifier: GPL-2.0-or-later
// QElectroTech places every part of every type, in every way it may be drawn. Each symbol must
// be the right drawing, with the type's pin name at the right place. EXPECT comes from the tables.
var placed = 0, n = 0;
function expect(what, uuid, want) {
    if (!uuid) return;
    placed++;
    var got = lib.terminals(0, uuid).join(", "), pins = want.pins.slice().sort().join(", ");
    if (got !== pins) lib.problem(what + ": pins are " + got + ", not " + pins);
    if (lib.drawing(0, uuid) !== want.drawing) lib.problem(what + ": drawn as " + lib.drawing(0, uuid) + ", not " + want.drawing);
}
Object.keys(EXPECT).forEach(type => {
    var parts = EXPECT[type], most = Math.max(...parts.map(ways => ways.length));
    for (var way = 0; way < most; way++) {
        n++;
        var y = 60 + Math.floor((n - 1) / 6) * 110, x = 60 + ((n - 1) % 6) * 190;
        var head = lib.head(0, type, "-D" + n, x, y);
        expect(type + " part 1", head, parts[0][0]);
        for (var p = 1; p < parts.length; p++) {
            var w = Math.min(way, parts[p].length - 1);
            expect(type + " part " + (p + 1) + " way " + (w + 1), lib.part(0, head, p, w, 0, x + p * 60, y), parts[p][w]);
        }
    }
});
lib.print(Object.keys(EXPECT).length + " types, " + n + " devices, " + placed + " symbols placed");
qet.save(OUT);
