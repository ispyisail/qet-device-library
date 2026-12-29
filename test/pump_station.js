// SPDX-License-Identifier: GPL-2.0-or-later
// The pump station: 400 V feeder, two motor starters, 24 V supply and PLC, on four sheets.
// Every device comes from a device type of this library, every symbol from its symbols.
var SHEETS = ["400 V feeder", "Motor starter 1", "Motor starter 2", "24 V supply and PLC"];
for (var s = 1; s < SHEETS.length; s++) qet.addFolio();
SHEETS.forEach((t, i) => qet.setFolioTitle(i, t));
var C = "company://qet_device_library/";

function put(sheet, symbol, x, y, what) {                        // a symbol that is no device
    var id = qet.addElement(sheet, C + symbol + ".elmt", x, y);
    if (!id) { lib.problem("could not place " + symbol); return; }
    if (what) qet.setElementInfo(sheet, id, "function", what);
    return { sheet: sheet, id: id };
}
function device(sheet, type, label, x, y, what) {
    var d = { sheet: sheet, id: lib.head(sheet, type, label, x, y), type: type };
    if (what) qet.setElementInfo(sheet, d.id, "function", what);
    return d;
}
function part(head, n, sheet, x, y, way) {
    return { sheet: sheet, id: lib.part(head.sheet, head.id, n, way || 0, sheet, x, y) };
}
function pin(e, name) {
    var list = qet.elementTerminals(e.sheet, e.id);
    if (list.length === 1) return 0;                             // a linked PLC channel is named by its address
    for (var i = 0; i < list.length; i++)
        if (list[i].replace(/^\d+: /, "").replace(/ \(\d+ conductor.*$/, "") === name) return i;
    lib.problem("no pin " + name + " among " + list.join("; "));
}
var wires = 0;
function wire(a, pa, b, pb, path) {                              // path: the corners, x y x y ...
    var i = pin(a, pa), j = pin(b, pb);
    if (!qet.addConductor(a.sheet, a.id, i, b.id, j)) { lib.problem("no wire " + pa + " - " + pb); return; }
    wires++;
    if (path) {
        var why = qet.setConductorPathBetween(a.sheet, a.id, i, b.id, j, path.map(c => c.join(",")).join(";"));
        if (why !== "set") lib.problem("wire " + pa + " - " + pb + " did not take its path (" + why + ")");
    }
}
function link(a, b) { if (!qet.linkElements(a.sheet, a.id, b.sheet, b.id)) lib.problem("no link"); }

// ---- sheet 1: feeder
var out = {}, x0 = { L1: 200, L2: 220, L3: 240, N: 280, PE: 300 };
var q0 = device(0, "CB-3P", "-Q0", 200, 240, "Main breaker");
Object.keys(x0).forEach((name, i) => {
    var t = device(0, name === "PE" ? "TB-PE" : "TB-FEED", "-X0:" + name, x0[name], 100);
    out[name] = put(0, "sheet_references/arrow_out", 900, 400 + 20 * i, name);
    var corner = [[x0[name], 400 + 20 * i]];
    if (i < 3) {
        wire(t, "2", q0, String(2 * i + 1));
        wire(q0, String(2 * i + 2), out[name], "1", corner);
    } else wire(t, "2", out[name], "1", corner);
});

// ---- sheet 4: the contactors' coils come first, their contacts are drawn on sheets 2 to 4
var psu = device(3, "PSU-24V-1PH", "-T1", 140, 180, "24 V DC");
var plc = device(3, "PLC-1764-24BWA", "-K10", 880, 180, "Pump control");
var coil = [device(3, "CONTACTOR-3P-1NO", "-QA1", 580, 430, "Pump 1"), device(3, "CONTACTOR-3P-1NO", "-QA2", 740, 430, "Pump 2")];
var plugs = [], sockets = [];

// ---- sheets 2 and 3: one starter each
[1, 2].forEach(n => {
    var inn = {}, next = {}, x = 300;
    ["L1", "L2", "L3", "PE"].forEach((name, i) => {
        inn[name] = put(n, "sheet_references/arrow_in", 100, 80 + 20 * i, name);
        link(out[name], inn[name]);
        if (n === 1 || name === "L1" || name === "PE") {
            next[name] = put(n, "sheet_references/arrow_out", 1000, 80 + 20 * i, name);
            wire(inn[name], "1", next[name], "1");
        }
    });
    var q = device(n, "MPCB-3P", "-Q" + n, x, 200, "Pump " + n);
    var k = part(coil[n - 1], 1, n, x, 320);
    var m = device(n, "MOTOR-3PH", "-M" + n, x, 640, "Pump " + n);
    sockets[n] = device(n, "SOCKET-3P+E-2C", "-XS" + n, x, 540);
    plugs[n] = device(n, "PLUG-3P+E-2C", "-XP" + n, x, 580);
    ["1", "2", "3", "PE"].forEach((name, i) => {
        var t = device(n, name === "PE" ? "TB-PE" : "TB-FEED", "-X" + n + ":" + name, x + 20 * i, 440);
        var at = x + 20 * i, rail = 80 + 20 * i, from = inn[["L1", "L2", "L3", "PE"][i]];
        if (i < 3) {
            wire(from, "1", q, String(2 * i + 1), [[at, rail]]);
            wire(q, String(2 * i + 2), k, String(2 * i + 1));
            wire(k, String(2 * i + 2), t, "1");
        } else wire(from, "1", t, "1", [[at, rail]]);
        wire(t, "2", sockets[n], name);
        wire(plugs[n], name, m, ["U1", "V1", "W1", "PE"][i]);
    });
    for (var name in next) out[name] = next[name];
});

// ---- sheet 4: supply
["L1", "N", "PE"].forEach((name, i) => {
    var a = put(3, "sheet_references/arrow_in", 100, 80 + 20 * i, name), y = 80 + 20 * i;
    link(out[name], a);
    wire(a, "1", psu, ["L", "N", "PE"][i], [[140 + 20 * i, y]]);
    wire(a, "1", plc, ["L1", "L2", "PE"][i], [[880 + 40 * i, y]]);
});
wire(psu, "+", plc, "VACVDC0", [[140, 320], [880, 320]]);
wire(psu, "+", plc, "VACVDC1", [[140, 320], [920, 320]]);     // O/1 has a supply terminal of its own
wire(psu, "-", plc, "DCCOM0", [[160, 300], [780, 300], [780, 150], [1080, 150]]);

// inputs: level switch and the two contactors' auxiliary contacts
function channel(symbol, io, x, y, what) {
    var c = put(3, "plc/" + symbol, x, y);
    qet.setPlcIO(3, plc.id, io, "function", what);
    if (!qet.linkElements(3, plc.id, 3, c.id, io)) lib.problem("PLC channel " + io + " not linked");
    return c;
}
var level = device(3, "LEVEL-SWITCH-NO", "-B1", 200, 380, "Sump level");
[[level, "Level high"], [part(coil[0], 2, 3, 320, 380), "Pump 1 runs"], [part(coil[1], 2, 3, 440, 380), "Pump 2 runs"]].forEach((row, i) => {
    var x = 200 + 120 * i;
    wire(psu, "+", row[0], "13", [[140, 320], [x, 320]]);
    wire(row[0], "14", channel("plc_input", i, x, 480, row[1]), "1");
});
// outputs: the coil runs only with its pump's plug in: the plug bridges C1 and C2
[1, 2].forEach(n => {
    var x = n === 1 ? 580 : 740;
    wire(channel("plc_output", 11 + n, x, 390, "Pump " + n), "1", coil[n - 1], "A1");
    var s1 = part(sockets[n], 1, 3, x, 540), s2 = part(sockets[n], 2, 3, x + 60, 540);
    var p1 = part(plugs[n], 1, 3, x, 580), p2 = part(plugs[n], 2, 3, x + 60, 580);
    wire(coil[n - 1], "A2", s1, "C1");
    wire(p1, "C1", p2, "C2", [[x, 600], [x + 60, 600]]);
    wire(psu, "-", s2, "C2", [[160, 300], [x + 60, 300]]);
});
qet.save(OUT);
lib.print(SHEETS.length + " sheets, " + wires + " wires");
