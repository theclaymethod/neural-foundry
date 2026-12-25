"""The font programs in real browsers, with scripting off and the network cut."""

import html
import json
import os
import re
from threading import Thread

import pytest

from geist_factory.compiler import build
from geist_factory.primitives.context_net import clauses, verdicts
from geist_factory.primitives.heads import elect
from geist_factory.recipes import LAB, network, recipe
from geist_factory.server import Handler, StaticServer, snapshot
from geist_factory.shaping import Shaper
from geist_factory.showcase import WEB
from geist_factory.verify import curated, shipped
from pixels import mismatches

playwright = pytest.importorskip("playwright.sync_api")

GPU = ["--enable-unsafe-webgpu", "--use-angle=metal"]
SCRIPTLESS = ["--blink-settings=scriptEnabled=false"]
LINES = [
    line
    for field in re.findall(
        r"<textarea[^>]*>\n(.*?)</textarea", (WEB / "wall.html").read_text(), re.S
    )
    for line in html.unescape(field).split("\n")
]
NEGATED, PRAISE, CHIP = (0xC2, 0x2F, 0x45), (0x14, 0x76, 0x4A), (0x1F, 0x4F, 0xD1)
CAT = (0xF0, 0x95, 0x4A)
COUNT = """async ([url, colors]) => {
  const image = await createImageBitmap(await (await fetch(url)).blob())
  const canvas = new OffscreenCanvas(image.width, image.height)
  const ctx = canvas.getContext('2d')
  ctx.drawImage(image, 0, 0)
  const { data } = ctx.getImageData(0, 0, image.width, image.height)
  return colors.map((c) => {
    let n = 0
    for (let i = 0; i < data.length; i += 4)
      n += c.every((v, j) => Math.abs(data[i + j] - v) < 12)
    return n
  })
}"""


@pytest.fixture(scope="module")
def browsers():
    with playwright.sync_playwright() as p:
        yield p


def machine(folder, base="sans"):
    return build(
        [
            network(shipped("scope"), chips=True),
            *(recipe(k) for k in LAB if k not in ("tokens", "bionic")),
        ],
        base=base,
        out=folder,
    )


def ink(browser, png, colors):
    """Count the pixels of each color with an ordinary scripted page."""
    import base64

    page = browser.new_page()
    url = "data:image/png;base64," + base64.b64encode(png).decode()
    counts = page.evaluate(COUNT, [url, colors])
    page.close()
    return counts


def verify_wall_without_javascript(browsers):
    """The font alone draws the wall, reacts to typing and obeys each switch."""
    scripted = browsers.chromium.launch()
    browser = browsers.chromium.launch(args=SCRIPTLESS)
    context = browser.new_context(
        java_script_enabled=False, viewport={"width": 1440, "height": 1000}
    )
    context.set_offline(True)
    page = context.new_page()
    remote = []
    page.on("request", lambda r: r.url.startswith("file:") or remote.append(r.url))
    page.goto((WEB / "wall.html").as_uri())
    page.wait_for_timeout(500)

    def colors(label):
        page.wait_for_timeout(200)
        shot = page.get_by_label(label).screenshot()
        return ink(scripted, shot, [NEGATED, PRAISE, CHIP, CAT])

    assert min(colors("Sentence network")[:2]) > 1000
    assert colors("Calculator")[2] > 1000
    assert colors("Maze game")[3] > 200
    box = page.get_by_label("Sentence network")
    box.fill("The demo was fast.")
    red, green = colors("Sentence network")[:2]
    assert not red and green > 500
    box.fill("The demo was never fast.")
    red, green = colors("Sentence network")[:2]
    assert red > 500 and not green
    page.locator(".exhibit", has=box).get_by_role("switch").click()
    assert not sum(colors("Sentence network"))
    assert not remote, remote
    browser.close()
    scripted.close()


@pytest.mark.parametrize("args", [[], GPU], ids=["software", "gpu"])
def verify_chromium_matches_harfbuzz(browsers, args):
    """Chromium must paint every line exactly as HarfBuzz lays it out."""
    font = WEB / "showcase.woff2"
    route = "wwwwsssswdddsddwwddwwddddssaassdd"
    wide = "0" * 32 + "1" + "0" * 32
    cases = [(line, []) for line in LINES]
    cases += [(line, [tag]) for line in LINES[-3:] for tag in ("ss02", "ss04", "ss05")]
    cases += [("hyperscaled a stakeholderization.", ["ss03"])]
    cases += [(f"maze: {route[:n]}", []) for n in (0, 4, 13, 25, 33)]
    cases += [(f"rule{n}: {wide}", []) for n in (30, 110, 150)]
    # Several programs on one short line leave the least work per character.
    cases += [("9*9= 9*9= 9*9= 9*9=", []), ("1+1= 26mi= 72% #0a0=", [])]
    browser = browsers.chromium.launch(args=args)
    wrong = mismatches(browser.new_page(), Shaper(font), font.read_bytes(), cases)
    browser.close()
    assert not wrong, [(text, pixels) for text, pixels, *_ in wrong]


def verify_typing_keeps_verdicts(browsers):
    """A verdict typed letter by letter must equal the same line laid out anew."""
    browser = browsers.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    page.goto((WEB / "wall.html").as_uri())
    page.wait_for_timeout(400)
    box = page.get_by_label("Sentence network")
    box.evaluate("e => (e.style.caretColor = 'transparent')")
    for text in (
        "inv n<3 | n=0 -> inc -> inc -> inc ?",
        "The launch was not for our team fast.",
        "[x] a [x] b [ ] [=]",
        "128*365=",
    ):
        box.fill("")
        for i, letter in enumerate(text, 1):
            box.press_sequentially(letter)
            if i % 3 and i < len(text):
                continue
            typed = box.screenshot()
            box.evaluate(
                "e => { const { value } = e; e.value = ''; e.offsetTop; e.value = value }"
            )
            assert typed == box.screenshot(), text[:i]
    browser.close()


def verify_rebuild_offline(tmp_path, browsers):
    """Train both networks and compile the whole wall with the network cut."""
    server = StaticServer(("127.0.0.1", 0), Handler)
    server.files = snapshot()
    Thread(target=server.serve_forever, daemon=True).start()
    browser = browsers.chromium.launch(args=GPU)
    context = browser.new_context(viewport={"width": 1440, "height": 1000})
    page = context.new_page()
    errors, requests = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    page.wait_for_selector("#offline[data-ready]", timeout=60000)
    context.set_offline(True)
    context.on("request", lambda r: requests.append(r.url))

    def get(button, within=page):
        with page.expect_download(timeout=60000) as download:
            within.get_by_role("button", name=button).click()
        path = tmp_path / download.value.suggested_filename
        download.value.save_as(path)
        return path

    page.locator(".opening summary").click()
    page.get_by_role("button", name="Retrain and rebuild here").click()
    page.wait_for_selector(".wall[data-rebuilt]", timeout=90000)
    made = json.loads(page.locator(".wall").get_attribute("data-rebuilt"))
    print("Rebuilt offline", made, page.locator("#device").inner_text())
    font = get("Download WOFF2", page.locator(".opening"))
    assert font.stat().st_size == made["woff2"]
    maze = get("Get font", page.locator(".exhibit").nth(1))
    export = get("Save this page without scripts")
    assert "<script" not in export.read_text()
    assert not errors and not [r for r in requests if r.startswith("http")]
    plain = browser.new_page()
    cases = [(line, []) for line in LINES]
    assert not mismatches(plain, Shaper(font), font.read_bytes(), cases)
    game = [("maze: wwwwsssswddd", [])]
    assert not mismatches(plain, Shaper(maze), maze.read_bytes(), game)
    print("Maze alone", maze.stat().st_size, "page", export.stat().st_size)
    browser.close()
    server.shutdown()
    server.server_close()


def verify_rows_keep_memory(tmp_path, browsers):
    """WebKit slices one unwrapped line, so a clause survives the row break."""
    machine(tmp_path, "mono")
    css = (tmp_path / "geist-mega.css").read_text()
    text = "The launch was not for our team by any measure ever reliable."
    page_of = lambda cls, wrap: (
        f"""<!doctype html><style>{css}
      body {{ margin: 20px; font-size: 18px; background: #fff }}
      #wrapped {{ white-space: pre-wrap; width: 48ch; height: 3lh; border: 0; font-size: inherit }}
      .geist-mega-rows > textarea {{ font-size: inherit }}</style>
      <div class="{cls}"><textarea class="geist-mega" id="{wrap}">{text}</textarea></div>"""
    )
    paint = browsers.chromium.launch()
    try:
        browser = browsers.webkit.launch(executable_path=os.environ.get("GEIST_WEBKIT"))
    except playwright.Error as error:
        paint.close()
        pytest.skip("WebKit is not installed: " + str(error).splitlines()[0])
    page = browser.new_page(viewport={"width": 700, "height": 460})
    seen = {}
    for kind, cls, wrap in (
        ("soft", "", "wrapped"),
        ("rows", "geist-mega-rows", "line"),
    ):
        (tmp_path / f"{kind}.html").write_text(page_of(cls, wrap))
        page.goto((tmp_path / f"{kind}.html").as_uri())
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(400)
        seen[kind] = ink(paint, page.screenshot(), [NEGATED, PRAISE])
    assert seen["soft"][0] == 0 and seen["soft"][1] > 300, seen
    assert seen["rows"][0] > 300 and seen["rows"][1] == 0, seen
    # A click on the second row must land after the first 48 characters.
    box = page.locator(".geist-mega-rows").bounding_box()
    row, column = box["height"] / 8, box["width"] / 48
    page.mouse.click(box["x"] + 10.1 * column, box["y"] + 1.5 * row)
    assert page.evaluate("document.querySelector('textarea').selectionStart") == 58
    page.keyboard.type("x")
    assert page.locator("textarea").input_value() == text[:58] + "x" + text[58:]
    browser.close()
    paint.close()


ENGINES = """async (phrases) => {
  const { internals } = await import('/trainer.js')
  const { gpuEngine, cpuEngine, balance, encode } = internals
  const words = [...new Set(phrases.flatMap(([p]) => p))]
  const task = {
    items: words.map((w) => [encode(w), [], 0]),
    phrases: balance(phrases.map(([p, k]) => [p.map((w) => words.indexOf(w)), k]), 3),
    heads: 8, outputs: 7, classes: 3, drop: 0.2,
  }
  const run = async (make) => {
    const engine = await make(task, 47)
    for (const [i, blend] of [0, 0.5, 1, 1].entries()) engine.step(i + 1, blend, 0.01)
    const w = [...(await engine.weights())]
    engine.close()
    return w
  }
  const [a, b] = [await run(gpuEngine), await run(cpuEngine)]
  return [a.length, Math.max(...a.map((v, i) => Math.abs(v - b[i])))]
}"""


def verify_trainer_references(browsers):
    """The page, the GPU, its CPU mirror and Python must agree."""
    server = StaticServer(("127.0.0.1", 0), Handler)
    server.files = snapshot()
    Thread(target=server.serve_forever, daemon=True).start()
    scope, code = shipped("scope"), shipped("code")
    data = curated("scopes.json")["validation"]
    phrases = [
        (clauses(line)[0], k)
        for k, text in enumerate(data.values())
        for line in text.splitlines()
    ]
    words = sorted(
        {
            w
            for dataset in curated("demo.json")
            for text in dataset["unseen"].values()
            for w in re.findall("[a-z]+", text.lower())
        }
    )
    browser = browsers.chromium.launch(channel="chrome")
    page = browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/architecture")
    seen = page.evaluate(
        """async ([scope, code, phrases, words]) => {
          const m = await import('/trainer.js')
          return [phrases.map(([p]) => m.verdicts(scope, p)), words.map((w) => m.classify(code, w))]
        }""",
        [scope, code, phrases, words],
    )
    assert seen[0] == [verdicts(scope, p) for p, _ in phrases]
    assert seen[1] == [elect(code, w) for w in words]
    count, worst = page.evaluate(ENGINES, phrases[::3])
    print("GPU and CPU engines", count, "weights, largest gap", worst)
    assert worst < 1e-3
    browser.close()
    server.shutdown()
    server.server_close()
