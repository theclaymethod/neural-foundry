import math, string
from ..compiler import SmartFontPlugin


def sparkline():
    def emit(c, ink, tags):
        digits = string.digits
        d = c.chars(digits)
        bar = {ch: c.paint(ch, "bar", ink) for ch in digits + "[],"}
        c.records["sparkline"]["styled"] = bar
        action = c.mapping((c.cmap[x], g) for x, g in bar.items())
        rules = []
        for count in range(2, 17):
            seq = [c.cmap["["], d] + [c.cmap[","], d] * (count - 1) + [c.cmap["]"]]
            rules.append("sub " + " ".join(g + "' lookup " + action for g in seq) + ";")
        c.lookup(rules)
        # The comma connects the right edge of the previous digit to the next.
        line = []
        for i in digits:
            y = 65 + int(i) * 79
            for j in digits:
                z = 65 + int(j) * 79
                w = c.width(",")
                bridge = c.clone(
                    ",",
                    [
                        (
                            c.shape(
                                (-8, y - 34),
                                (-8, y + 34),
                                (w + 8, z + 34),
                                (w + 8, z - 34),
                            ),
                            ink["chart"],
                        )
                    ],
                )
                line.append(f"sub {bar[i]} {bar[',']}' {bar[j]} by {bridge};")
        tag = tags["line"]
        c.lookup(line, tag)
        c.mapping(
            [
                (
                    bar[i],
                    c.clone(
                        i,
                        [
                            (
                                c.rect(-6, 31 + 79 * int(i), c.width(i) + 12, 68),
                                ink["chart"],
                            )
                        ],
                    ),
                )
                for i in digits
            ],
            tag,
        )

    return SmartFontPlugin(
        "sparkline",
        11,
        emit,
        {"chart": ("2959f5", "8da7ff"), "empty": ("00000000",)},
        ("line",),
    )


def hex_swatches(exact=("FF4F00",)):
    def emit(c, ink, tags):
        hashmark = c.cmap["#"]
        alphabet = string.hexdigits
        classes = [c.chars("".join(dict.fromkeys(f"{i:x}{i:X}"))) for i in range(16)]
        digit = c.chars(alphabet)
        word = c.chars(string.ascii_letters + string.digits + "_")
        w = c.width("#")
        radius = min(w * 0.44, 295)
        dot = c.shape(
            *[
                (
                    w / 2 + radius * math.cos(t * math.pi / 16),
                    310 - radius * math.sin(t * math.pi / 16),
                )
                for t in range(32)
            ]
        )

        def swatch(rgb):
            return c.clone("#", [(dot, c.color("hex." + rgb, rgb))])

        copies = {x: c.clone(x) for x in alphabet}
        protect = c.mapping((c.cmap[x], copies[x]) for x in alphabet)
        pd = c.group(copies.values())
        pc = [
            c.group(dict.fromkeys([copies[f"{i:x}"], copies[f"{i:X}"]]))
            for i in range(16)
        ]
        rules = []
        starts = {}
        for size in (6, 3):
            seq = " ".join([digit] * size)
            rules.append(f"ignore sub {hashmark}' {seq} {word};")

            def match(letters, target):
                op = c.mapping([(hashmark, target)])
                return (
                    f"sub {hashmark}' lookup {op} "
                    + " ".join(x + "' lookup " + protect for x in letters)
                    + ";"
                )

            for rgb in exact:
                if len(rgb) == size:
                    rules.append(match([classes[int(x, 16)] for x in rgb], swatch(rgb)))
            starts[size] = c.clone("#")
            rules.append(match([digit] * size, starts[size]))
        # Resolve high nibbles in three contextual passes. Protected digits
        # keep subsequent word classifiers out of the literal.
        c.lookup(rules)
        cache = {}
        for stage in range(3):
            next_states = {k: [] for k in starts}
            rules = []
            for size, states in starts.items():
                if stage == 0:
                    states = [states]
                for i in range(16):
                    targets = []
                    for j, g in enumerate(states):
                        n = j * 16 + i
                        if stage == 2:
                            if n not in cache:
                                cache[n] = swatch("".join(x * 2 for x in f"{n:03x}"))
                            target = cache[n]
                        else:
                            target = c.clone("#")
                        targets.append(target)
                    next_states[size].append(targets)
                    op = c.mapping(zip(states, targets))
                    context = " ".join([pd] * (stage * (size // 3)) + [pc[i]])
                    rules.append(f"sub {c.group(states)}' lookup {op} {context};")
            c.lookup(rules)
            starts = {
                k: [v[i][j] for j in range(len(v[0])) for i in range(16)]
                for k, v in next_states.items()
            }

    return SmartFontPlugin("hex", 12, emit)
