"""Prose syntax using only contextual substitutions and flat color layers."""

import string
from ..compiler import SmartFontPlugin
from ..primitives.word_rules import word_rules

SYNTAX = {
    "keyword": ("7336cd", "cfa4ff"),
    "constant": ("a05400", "ffb94e"),
    "string": ("168141", "83df9e"),
    "comment": ("71727a", "b5b7bf"),
    "entity": ("00787e", "61d5d1"),
}


def span(c, left, right, forms):
    # Candidate glyphs only become colored when a closing delimiter is found.
    pending = {x: c.clone(x) for x in forms if x != right or x == left}
    active = c.group(pending.values())
    step = c.mapping((c.cmap[x], g) for x, g in pending.items())
    end = c.mapping([(c.cmap[right], forms[right])])
    c.lookup(
        [
            f"sub {active} {c.cmap[right]}' lookup {end};",
            f"sub {c.cmap[left]}' lookup {step};",
            f"sub {active} {c.chars(pending)}' lookup {step};",
        ]
    )
    c.lookup(
        [
            f"rsub {active}' {c.group(forms.values())} by {c.group(forms[x] for x in pending)};"
        ]
    )
    c.mapping([(g, c.cmap[x]) for x, g in pending.items()], "calt")


def codeshape():
    def emit(c, ink, tags):
        def paint(chars, key):
            return {x: c.paint(x, "ghost", ink[key]) for x in chars}

        for left, right, key in [
            ('"', '"', "string"),
            ("`", "`", "string"),
            ("(", ")", "comment"),
        ]:
            span(c, left, right, paint(string.printable[:95], key))
        ident = string.ascii_letters + string.digits + "_"
        teal = paint(ident + "@", "entity")
        action = c.mapping((c.cmap[x], g) for x, g in teal.items())
        upper = c.chars(string.ascii_uppercase)
        letters = c.chars(string.ascii_letters)
        body = c.chars(ident)
        marked = c.group(teal.values())
        c.lookup(
            [
                f"sub {c.cmap['@']}' lookup {action} {body};",
                f"sub {letters} {upper}' lookup {action};",
                f"sub {body} {c.cmap['_']}' lookup {action} {body};",
                f"sub {marked} {body}' lookup {action};",
            ]
        )
        c.lookup([f"rsub {body}' {marked} by {c.group(teal[x] for x in ident)};"])
        nums = paint(string.digits + "$%.,xs", "constant")
        op = c.mapping((c.cmap[x], g) for x, g in nums.items())
        d = c.chars(string.digits)
        prev = c.group(nums[x] for x in string.digits)
        c.lookup(
            [
                f"sub {c.cmap['$']}' lookup {op} {d};",
                f"sub {d}' lookup {op};",
                f"sub {prev} {c.chars('.,')}' lookup {op} {d};",
                f"sub {prev} {c.chars('%xs')}' lookup {op};",
            ]
        )
        for role, words in [
            (
                "keyword",
                "if but however because therefore while unless instead when then not never only must should",
            ),
            ("comment", "note: actually basically roughly maybe"),
        ]:
            word_rules(words.split(), style="ghost", name="codeshape").emit(
                c, {"mark": ink[role]}, tags
            )
        c.records["codeshape"].pop("styled")

    return SmartFontPlugin("codeshape", 45, emit, SYNTAX)
