"""Train an Elman RNN, vector-quantize its hidden space, then lower to GSUB."""

import re, string
import numpy as np
from ..compiler import SmartFontPlugin
from .word_rules import STYLES


def tokens(text):
    return re.findall("[a-z]+", text.lower(), re.ASCII)


def predict(model, word):
    state = 0
    for x in word.lower():
        state = model["transition"][state][ord(x) - 97]
    return bool(model["head"][state])


def train(positive, negative, name, style="highlight", states=64, seed=0):
    if not 2 <= states <= 128:
        raise ValueError("Use 2 to 128 states")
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
    # Full-batch, class-balanced binary cross entropy, backprop through time.
    dim = 12
    params = [
        rng.normal(0, 0.22, (26, dim)),
        rng.normal(0, 0.18, (dim, dim)),
        rng.normal(0, 0.22, dim),
        np.zeros(1),
    ]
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
        err = (1 / (1 + np.exp(-(h[-1] @ out + bias))) - y) / np.where(
            y, len(pos), len(neg)
        )
        grads = [
            np.zeros_like(embed),
            np.zeros_like(rec),
            h[-1].T @ err,
            err.sum(keepdims=True),
        ]
        dh = err[:, None] * out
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
    return dict(
        version=1,
        name=name,
        style=style,
        transition=table.tolist(),
        head=((codebook @ out + bias) > 0).astype(int).tolist(),
    )


def neural_fsm(model):
    name = model["name"]
    table, head = model["transition"], model["head"]
    if (
        len(head) != len(table)
        or not 2 <= len(head) <= 128
        or any(
            len(row) != 26 or any(type(s) != int or not 0 < s < len(table) for s in row)
            for row in table
        )
    ):
        raise ValueError("Invalid neural states")

    def emit(c, ink, tags):
        alphabet = string.ascii_letters
        styles = {x: c.paint(x, model["style"], ink["mark"]) for x in alphabet}
        c.records[name]["styled"] = styles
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
        positive = [
            (g, x)
            for i, group in enumerate(states)
            if head[i]
            for x, g in group.items()
        ]
        if positive:
            final = c.group(g for g, x in positive)
            finish = c.mapping((g, styles[x]) for g, x in positive)
            c.lookup(
                [f"ignore sub {final}' {allstates};", f"sub {final}' lookup {finish};"]
            )
            c.lookup(
                [
                    f"rsub {allstates}' {c.group(styles.values())} by {c.group(styles[x] for g, x in items)};"
                ]
            )
        c.mapping([(g, c.cmap[x]) for g, x in items], "calt")

    return SmartFontPlugin(
        name, 60, emit, {"mark": STYLES[model["style"]]}, model=model
    )
