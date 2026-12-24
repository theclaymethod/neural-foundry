"""Real Chrome offline acceptance and independent font replay."""

import os
from pathlib import Path
from threading import Thread

import pytest

from geist_factory.browser import exported
from geist_factory.compiler import ASSETS, build
from geist_factory.recipes import recipe
from geist_factory.server import Handler, StaticServer, snapshot
from geist_factory.shaping import Shaper

playwright = pytest.importorskip("playwright.sync_api")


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


def exercise(url, folder, proof=None):
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(
            channel=os.getenv("GEIST_CHROME", "chrome"),
            headless=True,
            args=["--enable-blink-features=WebMCP,WebMCPTesting"],
        )
        context = browser.new_context(
            viewport={"width": 1560, "height": 938}, device_scale_factor=2
        )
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
            assert compact or all(
                a >= b for a, b in zip(training["losses"], training["losses"][1:])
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
                for ext in ("ttf", "woff2"):
                    with page.expect_download() as download:
                        page.locator("#" + ext).click()
                    destination = folder / ("browser." + ext)
                    download.value.save_as(destination)
                    assert destination.stat().st_size == report[ext + "Bytes"]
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
        assert not failures and not errors, (failures, errors)
        print("Offline reload OK", flush=True)
        browser.close()
        return outputs


def verify_offline_compiler(tmp_path):
    server = StaticServer(("127.0.0.1", 0), Handler)
    server.files = snapshot()
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        configs = exercise(f"http://127.0.0.1:{server.server_port}/", tmp_path)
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
