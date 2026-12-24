"""Forward candidate scan, closing pair, then reverse paint and rollback."""

import string
from ..compiler import SmartFontPlugin


def delimiter_span(delimiter="|", name="spoilers"):
    def emit(c, ink, tags):
        bar = c.cmap[delimiter]
        pending = {ch: c.clone(ch) for ch in string.printable[:95] if ch != delimiter}
        cover = {ch: c.paint(ch, "foil", ink) for ch in [*pending, delimiter]}
        start = c.clone(delimiter)
        active = c.group([start, *pending.values()])
        src = c.chars(pending)
        step = c.mapping((c.cmap[x], g) for x, g in pending.items())
        begin = c.mapping([(bar, start)])
        end = c.mapping([(bar, cover[delimiter])])
        c.lookup(
            [
                f"sub {active} {bar}' lookup {end} {bar}' lookup {end};",
                f"sub {bar}' lookup {begin} {bar}' lookup {begin};",
                f"sub {active} {src}' lookup {step};",
            ]
        )
        painted = c.group(cover.values())
        c.lookup(
            [f"rsub {c.group([*pending.values(), start])}' {painted} by {painted};"]
        )
        c.mapping([(g, c.cmap[x]) for x, g in pending.items()] + [(start, bar)], "calt")
        c.records[name]["styled"] = cover

    return SmartFontPlugin(
        name,
        0,
        emit,
        {
            "foil": ("303138", "c1c3cb", "00000000"),
            "secret": ("00000000", "00000000", "242424"),
        },
    )


def keycaps(
    keys=(
        "Cmd",
        "Shift",
        "Enter",
        "Ctrl",
        "Alt",
        "Tab",
        "Space",
        "Esc",
        "Option",
        *string.ascii_uppercase,
    ),
):
    def emit(c, ink, tags):
        forms = {x: c.paint(x, "key", ink) for x in sorted(set("[]" + "".join(keys)))}
        c.records["shortcuts"]["styled"] = forms
        action = c.mapping((c.cmap[x], g) for x, g in forms.items())
        c.lookup(
            [
                "sub "
                + " ".join(c.cmap[x] + "' lookup " + action for x in "[" + k + "]")
                + ";"
                for k in keys
            ]
        )

    return SmartFontPlugin(
        "shortcuts",
        10,
        emit,
        {"key": ("e8e8eb", "424348"), "shadow": ("b9bac0", "71727a")},
    )
