"""Real Chrome offline acceptance and independent font replay."""

import json
import os
import re
from pathlib import Path
from threading import Thread

import pytest

from geist_factory.browser import exported
from geist_factory.compiler import ASSETS, build
from geist_factory.recipes import recipe
from geist_factory.server import Handler, StaticServer, export, snapshot
from geist_factory.shaping import Shaper

playwright = pytest.importorskip("playwright.sync_api")


ROOT = Path(__file__).parents[1]
WEB = ROOT / "geist_factory" / "web"
FLOORS = {"corporate": 93, "code": 93, "prose": 90, "legal": 86}


def call(page, key, args=None):
    return page.evaluate(
        """async ([key, args]) => {
          const name = 'geist_factory_' + key
          const ctx = document.modelContext
          if (!ctx?.getTools || !ctx?.executeTool)
            return window.__geistFactoryWebMCP.callTool(name, args)
          const tool = (await ctx.getTools()).find(t => t.name === name)
          const raw = await ctx.executeTool(tool, args)
          const result = typeof raw === 'string' ? JSON.parse(raw) : raw
          if (result.error) throw Error(result.error)
          return result
        }""",
        [key, args or {}],
    )


def fit(page):
    page.locator("#fit").click()
    page.wait_for_function(
        "document.querySelector('#notice').textContent.endsWith('font ready')",
        timeout=120000,
    )
    assert page.locator("#fit").inner_text() == "Train"
    return page.locator("#validation").inner_text()


def fit_dataset(page, dataset):
    page.locator(f"#preset [value={dataset['id']}]").click()
    assert page.locator("#editor").input_value() == dataset["sample"]
    score = fit(page)
    print("Dataset", dataset["id"], score, page.locator("#notice").inner_text())
    assert float(score.split("%")[0]) >= FLOORS[dataset["id"]], score
    plain = "negative" if "negative" in dataset["train"] else "plain"
    for label, text in dataset["train"].items():
        result = call(page, "test_text", {"text": text})
        expected = "plain" if label == plain else label
        misread = [w["word"] for w in result["words"] if w["predicted"] != expected]
        assert not misread, (dataset["id"], label, misread)
    result = call(page, "test_text", {"text": "is use we us in it"})
    assert {w["rendered"] for w in result["words"]} == {"plain"}, result["words"]


def fit_scope(page):
    """Train the sentence network and compile it with every font program."""
    scope = json.loads((WEB / "scopes.json").read_text())
    page.locator("#preset [value=scope]").click()
    score = fit(page)
    vm = call(page, "get_skill", {"recipe": "vm"})["templates"]["vm"]["compile"]
    call(page, "compile_megafont", {**vm, "contextName": "scope"})
    print("Scope", score, page.locator("#status").inner_text(), flush=True)
    assert float(score.split("%")[0]) >= 95, score
    test = call(page, "test_text", {"text": scope["sample"]})
    assert test["verified"] and test["cursorPreserved"], test
    fast = [w["sentence"]["rendered"] for w in test["words"] if w["word"] == "fast"]
    assert fast == ["praise", "negated"], fast
    shown = {(a["plugin"], a["kind"]): a["text"] for a in test["annotations"]}
    assert shown["tasks", "result"] == "2/3" and shown["rewrites", "severity"]
    results = [a["text"] for a in test["annotations"] if a["plugin"] == "calculator"]
    assert results == ["168", "41.8km"], results


def telemetry(page, report):
    """The bar beside the download describes the font just built. Return its link."""
    shown = page.locator("#telemetry").inner_text()
    assert f"{report['woff2Bytes']:,} bytes" in shown, shown
    assert f"{report['lookups']:,} GSUB" in shown, shown
    assert re.search(r"\d GPOS", shown), shown
    assert 0 < float(page.locator("#ops").inner_text().rstrip("%")) < 100, shown
    page.locator("#copy").click()
    css = page.evaluate("navigator.clipboard.readText()")
    for rule in ("@font-face", "letter-spacing: 0", "unicode-bidi: plaintext"):
        assert rule in css, rule
    page.locator("#share").click()
    print("Telemetry", " ".join(shown.split()), flush=True)
    return page.evaluate("navigator.clipboard.readText()")


def exercise(url, folder, proof=None):
    datasets = json.loads((WEB / "demo.json").read_text())
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(
            channel=os.getenv("GEIST_CHROME", "chrome"),
            headless=True,
            args=["--enable-blink-features=WebMCP,WebMCPTesting"],
        )
        context = browser.new_context(
            viewport={"width": 1560, "height": 938}, device_scale_factor=2
        )
        context.grant_permissions(["clipboard-read", "clipboard-write"])
        page = context.new_page()
        errors, failures, requests = [], [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on(
            "console", lambda m: errors.append(m.text) if m.type == "error" else None
        )
        context.on("requestfailed", lambda r: failures.append((r.url, r.failure)))
        page.goto(url)

        def ready():
            page.wait_for_function(
                "document.querySelector('#offline').dataset.ready==='yes' && !document.querySelector('#copy').disabled",
                timeout=90000,
            )

        ready()
        print("Initial", page.locator("#status").inner_text(), flush=True)
        context.set_offline(True)
        assert not page.evaluate("navigator.onLine")
        context.on("request", lambda r: requests.append(r.url))
        print(
            "Native WebMCP",
            page.evaluate("!!document.modelContext?.executeTool"),
            flush=True,
        )
        skill = call(page, "get_skill")
        assert skill == page.evaluate(
            "window.__geistFactoryWebMCP.callTool('geist_factory_get_skill', {})"
        )
        info = call(page, "list_plugins")
        assert info["offlineReady"] and info["webgpu"], info
        page.locator("ui-tabs-tab[value=train] button").click()
        for dataset in datasets:
            fit_dataset(page, dataset)
        fit_scope(page)
        outputs = {}
        for key in ("voice", "syntax", "prose", "utility"):
            config = skill["templates"][key]
            compact = key != "utility"
            training = call(
                page, "train_webgpu", {**config["train"], "compact": compact}
            )
            assert training["pluginName"] == config["compile"]["pluginName"]
            assert ("plugin" in training) != compact
            assert (
                training["backend"] == "webgpu"
                and training["finalLoss"] < training["initialLoss"]
            )
            report = call(page, "compile_megafont", config["compile"])
            test = call(page, "test_text", config["test"])
            print(
                key,
                training["adapter"],
                training["trainMs"],
                training["initialLoss"],
                training["finalLoss"],
                training["correct"],
                training["validationCount"],
                report["compileMs"],
                report["ttfBytes"],
                report["woff2Bytes"],
                [(w["word"], w["rendered"]) for w in test["words"]],
                flush=True,
            )
            assert test["verified"] and test["cursorPreserved"]
            assert any(
                w["rendered"] not in ("plain", "earlier plugin") for w in test["words"]
            )
            outputs[key] = (config, training.get("plugin"))
            if key == "utility":
                page.locator("ui-tabs-tab[value=studio] button").click()
                page.locator("ui-tabs-panel[value=studio] summary").click()
                for ext in ("ttf", "woff2"):
                    with page.expect_download() as download:
                        page.locator("#" + ext).click()
                    destination = folder / ("browser." + ext)
                    download.value.save_as(destination)
                    assert destination.stat().st_size == report[ext + "Bytes"]
                link = telemetry(page, report)
                shared = page.locator("#editor").input_value()
                if proof:
                    page.evaluate("document.activeElement.blur()")
                    page.screenshot(path=proof)
        # Loading a base through the actual file picker automatically builds it.
        custom = [ASSETS / "JetBrainsMono.ttf"]
        if os.environ.get("GEIST_EXTRA_BASES"):
            custom.extend(map(Path, os.environ["GEIST_EXTRA_BASES"].split(os.pathsep)))
        for base in custom:
            previous = page.locator("#woff2").get_attribute("href")
            page.locator("#file").set_input_files(base)
            page.wait_for_function(
                "old=>{const a=document.querySelector('#woff2');return a.hasAttribute('href')&&a.href!==old}",
                arg=previous,
                timeout=90000,
            )
            assert call(page, "list_plugins")["customFont"] == base.name
            assert call(
                page,
                "test_text",
                {"text": "synergization [Cmd] #FF4F00 [2,3]", "ss01": True},
            )["verified"]
            print("Custom", base.name, page.locator("#status").inner_text(), flush=True)
        assert not requests, requests
        print("Offline actions: zero requests, failures", failures, flush=True)
        # Reload is a separate cache test. Requests for cached files are expected.
        page.reload()
        ready()
        assert (
            call(page, "get_skill", {"recipe": "syntax"})["templates"]["syntax"]
            == skill["templates"]["syntax"]
        )
        for preset, active in {
            "codeshape-neural": ["codeshape", "prose-reader"],
            "codeshape": ["codeshape"],
        }.items():
            page.goto(f"{url}?preset={preset}")
            ready()
            page.wait_for_function(
                "document.querySelector('#fit').disabled === false", timeout=90000
            )
            assert call(page, "list_plugins")["activeMix"] == active
            text = page.locator("#editor").input_value()
            words = call(page, "test_text", {"text": text})["words"]
            print("Preset", preset, [(w["word"], w["rendered"]) for w in words])
        assert link.startswith(url + "?preset="), link
        page.goto(link)
        ready()
        reopened = call(page, "list_plugins")["activeMix"]
        assert sorted(reopened) == sorted(config["compile"]["mix"]), reopened
        assert page.locator("#editor").input_value() == shared
        print("Copied preset link reopens its setup", len(link), flush=True)
        if url.count("/") > 3:
            page.goto(url.rstrip("/") + "?preset=codeshape")
            ready()
            assert page.url == url + "?preset=codeshape"
            print("Offline without the trailing slash OK", flush=True)
        assert not failures and not errors, (failures, errors)
        print("Offline reload OK", flush=True)
        browser.close()
        return outputs


def verify_export(tmp_path):
    base = "/geist-foundry"
    folder = export(base, tmp_path)
    assert folder == tmp_path / "geist-foundry"
    line = (folder / "sw.js").read_text().splitlines()[2]
    paths = json.loads(line.removeprefix("const FILES=").removesuffix(";"))
    pages = {base + "/": "index.html", base + "/architecture": "architecture.html"}
    cached = {pages.get(p, p.removeprefix(base + "/")) for p in paths}
    assert cached | {"sw.js"} == {f.name for f in folder.iterdir()}
    for bad in ("geist-foundry", "/../up"):
        with pytest.raises(ValueError):
            export(bad, tmp_path)


@pytest.mark.parametrize("base", ["", "/geist-foundry"])
def verify_offline_compiler(tmp_path, base):
    for dataset in json.loads((WEB / "demo.json").read_text()):
        folder = ROOT / "examples" / "train_data" / dataset["folder"]
        for label in dataset["train"]:
            for part, prefix in (("train", ""), ("unseen", "unseen-")):
                text = (folder / f"{prefix}{label}.txt").read_text().strip()
                assert text == dataset[part][label], (dataset["id"], label)
    server = StaticServer(("127.0.0.1", 0), Handler)
    server.files = snapshot(base)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        configs = exercise(f"http://127.0.0.1:{server.server_port}{base}/", tmp_path)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
    options, model = configs["utility"]
    build(
        [recipe(k) for k in options["compile"]["mix"]] + [exported(model)],
        base=options["compile"]["baseFont"],
        out=tmp_path,
    )
    reference = Shaper(tmp_path / "geist-mega.ttf")
    for ext in ["ttf", "woff2"]:
        actual = Shaper(tmp_path / ("browser." + ext))
        for line in options["test"]["text"].splitlines() + [
            "synergization milk",
            "[K] [Shift] ||test|| #0a0",
        ]:
            for line_mode in [True, False]:
                assert actual.shape(line, ss01=line_mode) == reference.shape(
                    line, ss01=line_mode
                )
        assert actual.font["CPAL"].palettes == reference.font["CPAL"].palettes
        assert actual.font["COLR"].compile(actual.font) == reference.font[
            "COLR"
        ].compile(reference.font)
