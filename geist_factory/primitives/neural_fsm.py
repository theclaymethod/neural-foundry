"""Train an Elman RNN, vector-quantize its hidden space, then lower to GSUB."""

import re, string
from ..compiler import SmartFontPlugin
from .word_rules import STYLES


def tokens(text):
    return re.findall("[a-z]+", text.lower(), re.ASCII)


def predict(model, word):
    state = 0
    for x in word.lower():
        state = model["transition"][state][ord(x) - 97]
    return model["head"][state]


def train(positive, negative, name, style="highlight", states=64, seed=0, classes=None):
    import numpy as np

    if not 2 <= states <= 128:
        raise ValueError("Use 2 to 128 states")
    if classes:
        from ..recipes.codeshape import SYNTAX

        if (
            "plain" not in classes
            or not 2 <= len(classes) <= 6
            or not set(classes) <= set(SYNTAX) | {"plain"}
        ):
            raise ValueError("Supply plain and 1 to 5 syntax classes")
        labels_list = ["plain"] + [k for k in classes if k != "plain"]
        groups = [tokens(classes[k]) for k in labels_list]
        if not all(groups):
            raise ValueError("Empty syntax class")
        pos, neg = groups[0], sum(groups[1:], [])
    else:
        pos, neg = tokens(positive), tokens(negative)
    if not pos or not neg:
        raise ValueError("Both classes need ASCII words")
    rng = np.random.default_rng(seed)
    words = pos + neg
    y = np.array([1.0] * len(pos) + [0.0] * len(neg))
    length = np.array(list(map(len, words)))
    steps = length.max()
    x = np.zeros((steps, len(words)), dtype=int)
    for i, w in enumerate(words):
        x[: len(w), i] = [ord(ch) - 97 for ch in w]
    # Full-batch, class-balanced cross entropy, backprop through time.
    dim = 12
    params = [
        rng.normal(0, 0.22, (26, dim)),
        rng.normal(0, 0.18, (dim, dim)),
        rng.normal(0, 0.22, dim),
        np.zeros(1),
    ]
    if classes:
        y = np.repeat(np.arange(len(groups)), list(map(len, groups)))
        params[2:] = [rng.normal(0, 0.22, (dim, len(groups))), np.zeros(len(groups))]
    momentum = [np.zeros_like(p) for p in params]
    variance = [np.zeros_like(p) for p in params]
    embed, rec, out, bias = params
    for epoch in range(1, 91):
        h = [np.zeros((len(y), dim))]
        for t, chars in enumerate(x):
            h.append(
                np.where(
                    (t < length)[:, None], np.tanh(h[-1] @ rec + embed[chars]), h[-1]
                )
            )
        if classes:
            logits = h[-1] @ out + bias
            probs = np.exp(logits - logits.max(axis=1, keepdims=True))
            err = (
                probs / probs.sum(axis=1, keepdims=True) - np.eye(len(groups))[y]
            ) / np.bincount(y)[y, None]
        else:
            err = (1 / (1 + np.exp(-(h[-1] @ out + bias))) - y) / np.where(
                y, len(pos), len(neg)
            )
        grads = [
            np.zeros_like(embed),
            np.zeros_like(rec),
            h[-1].T @ err,
            err.sum(axis=0) if classes else err.sum(keepdims=True),
        ]
        dh = err @ out.T if classes else err[:, None] * out
        for t in reversed(range(steps)):
            live = (t < length)[:, None]
            dz = dh * (1 - h[t + 1] ** 2) * live
            np.add.at(grads[0], x[t], dz)
            grads[1] += h[t].T @ dz
            dh = dz @ rec.T + dh * (~live)
        for p, g, m, v in zip(params, grads, momentum, variance):
            m[:] = 0.9 * m + 0.1 * g
            v[:] = 0.999 * v + 0.001 * g * g
            p -= (
                0.023
                * (m / (1 - 0.9**epoch))
                / (np.sqrt(v / (1 - 0.999**epoch)) + 1e-8)
            )
    # State zero is always the word reset. Include exploratory paths for
    # transitions on character pairs absent from the training corpus.
    samples = np.vstack([a[t < length] for t, a in enumerate(h[1:])])
    cloud = np.vstack(
        [
            samples,
            np.tanh(
                samples[rng.integers(len(samples), size=512)] @ rec
                + embed[rng.integers(26, size=512)]
            ),
        ]
    )
    centers = cloud[rng.choice(len(cloud), states - 1, replace=False)].copy()

    def nearest(points):
        return ((centers**2).sum(1) - 2 * points @ centers.T).argmin(axis=-1)

    for _ in range(24):
        labels = nearest(cloud)
        for j in np.unique(labels):
            centers[j] = cloud[labels == j].mean(0)
    codebook = np.vstack([np.zeros(dim), centers])
    table = 1 + nearest(np.tanh((codebook @ rec)[:, None, :] + embed))
    if classes:
        return dict(
            version=2,
            name=name,
            classes=labels_list,
            transition=table.tolist(),
            head=(codebook @ out + bias).argmax(axis=1).tolist(),
        )
    return dict(
        version=1,
        name=name,
        style=style,
        transition=table.tolist(),
        head=((codebook @ out + bias) > 0).astype(int).tolist(),
    )


def neural_fsm(model):
    from ..recipes.codeshape import SYNTAX

    name = model["name"]
    classes = model.get("classes")
    if classes:
        if (
            classes[0] != "plain"
            or not 2 <= len(classes) <= 6
            or len(set(classes)) != len(classes)
            or not set(classes[1:]) <= SYNTAX.keys()
        ):
            raise ValueError("Invalid syntax classes")
        palette = {k: SYNTAX[k] for k in classes[1:]}
    else:
        palette = {"mark": STYLES[model["style"]]}
    table, head = model["transition"], model["head"]
    if (
        any(
            type(x) != int or not 0 <= x < (len(classes) if classes else 2)
            for x in head
        )
        or len(head) != len(table)
        or not 2 <= len(head) <= 128
        or any(
            len(row) != 26 or any(type(s) != int or not 0 < s < len(table) for s in row)
            for row in table
        )
    ):
        raise ValueError("Invalid neural states")

    def emit(c, ink, tags):
        alphabet = string.ascii_letters
        styles = {
            k: {
                x: c.paint(x, "ghost" if classes else model["style"], ink[k])
                for x in alphabet
            }
            for k in palette
        }
        if classes:
            c.records[name]["classes"] = styles
        else:
            c.records[name]["styled"] = styles["mark"]
        c.records[name]["states"] = len(table)
        states = [{} for _ in table]
        actions = []
        for row in table:
            pairs = []
            for x in alphabet:
                group = states[row[ord(x.lower()) - 97]]
                if x not in group:
                    group[x] = c.clone(x)
                pairs.append((c.cmap[x], group[x]))
            actions.append(c.mapping(pairs))
        letters = c.chars(alphabet)
        c.lookup(
            [
                f"sub {c.group(group.values())} {letters}' lookup {actions[i]};"
                for i, group in enumerate(states)
                if group
            ]
            + [f"sub {letters}' lookup {actions[0]};"]
        )
        items = [(g, x) for group in states for x, g in group.items()]
        allstates = c.group(g for g, x in items)
        terminal = [
            (g, styles[classes[head[i]] if classes else "mark"][x])
            for i, group in enumerate(states)
            if head[i]
            for x, g in group.items()
        ]
        if terminal:
            final = c.group(g for g, _ in terminal)
            finish = c.mapping(terminal)
            c.lookup(
                [f"ignore sub {final}' {allstates};", f"sub {final}' lookup {finish};"]
            )
            for forms in styles.values():
                c.lookup(
                    [
                        f"rsub {allstates}' {c.group(forms.values())} by {c.group(forms[x] for g, x in items)};"
                    ]
                )
        c.mapping([(g, c.cmap[x]) for g, x in items], "calt")

    return SmartFontPlugin(name, 60, emit, palette, model=model)
