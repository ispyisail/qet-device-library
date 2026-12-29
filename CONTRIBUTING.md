# Contributing

New parts, new device types and corrections are all welcome. You do not need to be a programmer.

## The easy way: open an issue
[Open an issue](https://github.com/ispyisail/qet-device-library/issues) if something is wrong or missing. Please give:

- the maker and the full order number;
- a link to the maker's data sheet, with the page that shows the terminals;
- for a mistake: what the library says, and what the document or the real device says.

A wrong terminal number matters most. Report it even if you are not sure.

## Add parts or device types yourself
You need Python 3.11 or later, nothing else. Fork the repository, clone your fork, and work in a new branch.

**1. Look for a device type that fits.** Search `types/` for the terminal names. Many products share one type: a new
relay with A1-A2, 11-12-14 and 21-22-24 is only a new part with the type `RELAY-2CO`.

**2. Put your parts in `inbox/`**, a folder you make yourself, as a `.csv` file. For example `inbox/my-relays.csv`:

    manufacturer,order number,description,device type,category,rated voltage,source
    Example,EX-2CO-24,"Plug-in relay, 2 changeover contacts",RELAY-2CO,Relays,24 V DC,"Example data sheet 123, 2026, page 4"

Leave the device type empty if you have no document that shows the terminals. The README lists the other columns.

**3. If no type fits, write one** in a `.toml` file, for example `inbox/my-types.toml`:

    [[type]]
    name = "EXAMPLE-RELAY-3NO"
    text = "Relay, 3 NO"
    source = "Example data sheet 123, 2026, page 4: coil A1-A2, contacts 13-14, 23-24 and 33-34"
    part = [
      { symbol = "coil", pins = "A1 A2" },
      { symbol = "contact_no", pins = "13 14" },
      { symbol = "contact_no", pins = "23 24" },
      { symbol = "contact_no", pins = "33 34" },
    ]

Pin names go in the order of the symbol's terminals. If the device has linked contacts, its coil or box comes first.
A device that no symbol fits gets a box, made from the table:

    { box = "example_box", name = "Example box, 7 terminals", title = "TIMER", kind = "coil", top = "A1 B1 B2 B3", bottom = "A2 Y1 Y2" },

`kind = "coil"` is for a box that has linked contacts; leave it out for a box that stands alone. Keep the
title short enough to fit in the box. If the check says a box is the same drawing as another, use that one with your own
pin names: `{ symbol = "its_name", pins = "..." }`. `types/` has many examples to copy.

**4. Check it:**

    python3 tools/batch.py run

What passes waits in `review/<batch>/`. Open `parts.html` or `types.html` there and compare every line with the maker's
document. What fails is in `held.csv` or `held.toml` with the reason: correct it and put it back in `inbox/`.

**5. Accept it, build and check:**

    python3 tools/batch.py accept my-types      # types before the parts that need them
    python3 tools/batch.py accept my-relays
    python3 tools/qetlib.py build
    python3 tools/qetlib.py check

`accept` marks the pin names as checked, so use it only after you have compared them. The check must end with
`0 problem(s)`.

**6. Open a pull request** with the new files in `parts/` and `types/`. Keep it to one maker or one kind of product, so
it can be checked. Say which documents you used, what you tested, and anything you are unsure of. If you can, open the
device in QElectroTech and add a picture. The drawing tests in the README need a QElectroTech build; you may leave them
out, but say so.

To correct something already in the library, edit the file in `parts/` or `types/` directly, then do the build and check
of step 5.

## What will be accepted
- **Every part and type names its source:** the document, its date or number, and the page.
- **Pin names come from the maker's document or the real device**, never from memory, a guess or a similar product. If
  two documents disagree, say so in the source.
- **Facts only.** Write descriptions in your own words. Do not copy drawings, pictures or text from a catalogue or from
  other software.
- **No maker's name on a symbol or in its name.** Makers belong in `parts/`.
- **No new drawing where an old one or a box will do.** The check refuses a second symbol with the same drawing. A new
  one goes in `symbols/`, with a device type that uses it; say in the pull request why it is needed.
- **No prices, stock numbers, customer names or project names.**
- **AI tools are fine for collecting data, but a person must compare every pin name with the document** before the pull
  request. Say if you used one.

This is a library for drawing. It does not replace the maker's instructions: always check the terminals against the real
device before wiring, above all for safety equipment.

## Licence
By contributing you agree that your work is passed on under the licences of this repository: `ELEMENTS.LICENSE` for
symbols, device types and parts, and the GNU GPL, version 2 or later, for programs. Only send what you have the right to
share.
