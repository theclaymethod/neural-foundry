from ..compiler import SmartFontPlugin

STYLES = {
    "redline": ("ed3825", "ff7064"),
    "highlight": ("ffe767", "825c17"),
    "ghost": ("96989c", "86878a"),
    "strike": ("ec493e", "fa7371"),
    "wavy": ("ed3825", "ff7064"),
}


def word_rules(words, style="redline", case="fold", name="redline", priority=40):
    if case not in ("fold", "exact", "title"):
        raise ValueError("case")
    words = sorted(
        set(w.strip() for w in words if w.strip()), key=lambda w: (-len(w), w)
    )
    if not words:
        raise ValueError("Provide at least one word")

    def emit(c, ink, tags):
        def variants(ch):
            return (
                "".join(dict.fromkeys(ch.lower() + ch.upper()))
                if case == "fold"
                else ch
            )

        chars = sorted(
            {
                x
                for w in words
                for ch in (w.title() if case == "title" else w)
                for x in variants(ch)
            }
        )
        if not set(chars) <= c.cmap.keys():
            raise ValueError("Missing glyph in marker text")
        forms = {x: c.paint(x, style, ink["mark"]) for x in chars}
        c.records[name]["styled"] = forms
        action = c.mapping((c.cmap[x], g) for x, g in forms.items())
        boundary = c.group(
            dict.fromkeys(
                [g for x, g in c.cmap.items() if x.isalnum() or x == "_"] + c.words
            )
        )
        # Separate guards per length allow a shorter fallback on a failed phrase.
        for size in sorted({len(w) for w in words}, reverse=True):
            rules = []
            for w in words:
                if len(w) != size:
                    continue
                seq = [
                    c.chars(variants(ch))
                    for ch in (w.title() if case == "title" else w)
                ]
                marked = " ".join(x + "'" for x in seq)
                rules.extend(
                    [
                        f"ignore sub {boundary} {marked}, {marked} {boundary};",
                        "sub " + " ".join(x + "' lookup " + action for x in seq) + ";",
                    ]
                )
            c.lookup(rules)

    return SmartFontPlugin(name, priority, emit, {"mark": STYLES[style]})
