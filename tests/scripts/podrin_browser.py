"""Optional Chromium tests for the demo and guide. Run with make test-player."""

import io
import os
import wave
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

from scripts import build_pages

BASE = "https://example.org/Example-Project/"


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=os.getenv("PLAYWRIGHT_CHROMIUM_CHANNEL"))
        yield browser
        browser.close()


@pytest.fixture(scope="module")
def silence():
    """Forty seconds of seekable audio, with no external requests or codecs."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as stream:
        stream.setparams((1, 2, 8000, 0, "NONE", ""))
        stream.writeframes(bytes(40 * 8000 * 2))
    return buffer.getvalue()


@pytest.mark.parametrize("mobile", [False, True], ids=["desktop", "phone"])
def test_podrin_player(browser, mobile, source, shows, silence):
    # Block the remote artwork in phone mode to exercise the local cover fallback.
    if mobile:
        shows["sample-1"]["params"]["art"] = "https://is1-ssl.mzstatic.com/show/600x600bb.png"
    output = build_pages.build_pages(BASE, shows, root=source)
    viewport = {"width": 390, "height": 844} if mobile else {"width": 1280, "height": 900}
    page = browser.new_page(
        viewport=viewport,
        is_mobile=mobile,
        has_touch=mobile,
        reduced_motion="reduce" if mobile else "no-preference",
    )
    media = []
    errors = []

    def serve(route):
        request = route.request
        url = urlsplit(request.url)
        if url.hostname == "audio.example.org":
            media.append(url.path)
            # Exercise Chromium's native play, pause and seeking with a local WAV.
            start = int(request.headers.get("range", "bytes=0-").split("=")[1].split("-")[0])
            route.fulfill(
                status=206,
                content_type="audio/wav",
                headers={
                    "Accept-Ranges": "bytes",
                    "Content-Range": f"bytes {start}-{len(silence)-1}/{len(silence)}",
                },
                body=silence[start:],
            )
        elif request.url.startswith(BASE):
            path = output / url.path.removeprefix(urlsplit(BASE).path)
            route.fulfill(path=path / "index.html" if path.is_dir() else path)
        else:
            route.abort()

    def activate(selector):
        item = page.locator(selector)
        if mobile:
            item.tap()
        else:
            item.click()

    page.on("pageerror", errors.append)
    page.route("**/*", serve)
    page.set_default_timeout(5000)
    try:
        page.goto(BASE + "demo/")
        header = page.locator(".site-header")
        height = header.evaluate("el => el.offsetHeight")
        # A resize must not add another border to the measured toolbar height.
        page.evaluate("for (let i = 0; i < 6; i++) window.dispatchEvent(new Event('resize'))")
        expect(header).to_have_js_property("offsetHeight", height)
        if mobile:
            # Very short transitions can still trigger animation work in WebKit.
            expect(page.locator("#nav-toggle")).to_have_css("transition-duration", "0s")
            page.evaluate("window.podrinToast('Test')")
            expect(page.locator(".toast")).to_have_css("animation-name", "none")
            expect(page.locator(".toast")).to_have_css("opacity", "1")
            activate("#nav-toggle")
        activate("#search-toggle-mobile" if mobile else "#search-toggle")
        page.locator("#search-input").fill("roster")
        activate("a.search-item")
        expect(page).to_have_url(BASE + "demo/sample-1/")
        audio = page.locator("audio")
        expect(audio).to_have_count(1)
        expect(audio).to_have_js_property("controls", False)
        expect(page.locator(".player-cover")).to_be_in_viewport()
        fallback = BASE + "demo/assets/favicon.svg"
        expect(page.locator(".player-cover")).to_have_js_property("src", fallback)
        assert not media
        mute = page.locator(".mute-btn")
        expect(mute.locator(".icon-vol")).to_be_visible()
        expect(mute.locator(".icon-muted")).to_be_hidden()
        if not mobile:
            page.locator(".vol-range").fill("0.4")
        activate(".mute-btn")
        expect(audio).to_have_js_property("muted", True)
        expect(mute).to_have_attribute("aria-pressed", "true")
        expect(mute.locator(".icon-vol")).to_be_hidden()
        expect(mute.locator(".icon-muted")).to_be_visible()
        if not mobile:
            page.keyboard.press("m")
            expect(audio).to_have_js_property("muted", False)
            expect(page.locator(".vol-range")).to_have_value("0.4")
            page.locator(".vol-range").fill("0")
            activate(".mute-btn")
            expect(audio).to_have_js_property("volume", 0.4)
            activate(".mute-btn")
        # Pausing while the first play() promise is pending should not show an error.
        page.locator("#ep-player .player-btn").evaluate("btn => { btn.click(); btn.click() }")
        expect(audio).to_have_js_property("paused", True)
        assert not page.locator("#ep-player").get_attribute("data-player-error")
        activate("#ep-player .player-btn")
        expect(audio).to_have_js_property("duration", 40)
        expect(page.locator(".row-play").first).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#ep-player .player-btn")).to_have_accessible_name("Pausa")
        assert media[0] == "/a.mp3"
        activate("#ep-player .player-btn")
        expect(audio).to_have_js_property("paused", True)
        activate("#ep-player .seek-forward")
        assert audio.evaluate("audio => audio.currentTime") >= 15
        activate("#ep-player .seek-back")
        assert audio.evaluate("audio => audio.currentTime") < 5
        page.locator(".row-play").last.evaluate("b => b.scrollIntoView({block:'center'})")
        activate("[data-episode]:last-child .row-play")
        expect(page.locator(".row-play").last).to_have_attribute("aria-pressed", "true")
        expect(audio).to_have_js_property("duration", 40)
        assert media[-1] == "/b.mp3"
        activate("#open-full-player")
        expect(page.locator("#fp-title")).to_have_text("Andra avsnittet")
        expect(page.locator("#fp-pod")).to_have_text("Röster & ljud")
        expect(page.locator("#fp-cover")).to_have_js_property("src", fallback)
        if mobile:
            page.set_viewport_size({"width": 844, "height": 390})
        for selector in ("#fp-cover", "#fp-play", "#fp-speed"):
            expect(page.locator(selector)).to_be_in_viewport(ratio=0.98)
        activate("#fp-play")
        expect(audio).to_have_js_property("paused", True)
        expect(page.locator("#fp-play")).to_have_accessible_name("Spela")
        activate("#fp-speed")
        expect(audio).to_have_js_property("playbackRate", 1.25)
        activate(".full-player-close")
        expect(page.locator("#full-player")).to_have_attribute("aria-hidden", "true")
        expect(page.locator(".is-selected.speed-opt")).to_have_attribute("data-rate", "1.25")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert not errors
    finally:
        page.close()


def test_project_guide(browser, source, shows):
    output = build_pages.build_pages(BASE, shows, root=source)

    def serve(route):
        if route.request.url.startswith(BASE):
            path = output / urlsplit(route.request.url).path.removeprefix(urlsplit(BASE).path)
            route.fulfill(path=path / "index.html" if path.is_dir() else path)
        else:
            route.abort()

    for locale, width in [("", 820), ("sv/", 390)]:
        page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
        page.route("**/*", serve)
        try:
            page.goto(BASE + locale)
            page.evaluate("document.fonts.ready")
            assert page.evaluate("document.documentElement.scrollWidth") == width
            expect(page.locator("a[rel=author]")).to_have_text("Johan Caripson")
            if not locale:
                logo = page.locator(".masthead .brand").bounding_box()
                menu = page.locator(".section-nav").bounding_box()
                assert logo["x"] + logo["width"] < menu["x"]
            for device in ("iMac", "iPad", "iPhone"):
                link = page.locator(f'[data-device="{device}"]')
                link.click()
                expect(page.locator("dialog")).to_be_visible()
                expect(page.locator("#view-title")).to_contain_text(device)
                page.locator("dialog img").evaluate("img => img.decode()")
                page.keyboard.press("Escape")
                expect(link).to_be_focused()

            page.locator(".paper-link").click()
            expect(page.locator("#view-title")).to_contain_text("Paper")
            page.locator("dialog button").click()
            page.locator(".customize [data-command]").click()
            expect(page.locator("#example-command")).to_have_text(
                "make multisite-preview THEME=paper"
            )
            expect(page.locator("#preview-location")).to_have_text("http://127.0.0.1:1320/")
            page.locator("#languages [data-command]").click()
            expect(page.locator("#example-command")).to_have_text("make multisite-preview")
            page.locator("#example").select_option(index=0)
            expect(page.locator("#example-command")).to_have_text("make demo-preview")
            expect(page.locator("#preview-location")).to_have_text("http://127.0.0.1:1314/")
            for country in build_pages.MARKETS:
                page.locator(f'label[for="market-{country}"]').click()
                expect(page.locator(".market-sample:visible")).to_contain_text(
                    f"_index.{country}.md"
                )
        finally:
            page.close()
