"""Browser proof against a local preview or the public HTTPS distribution."""

import hashlib
import sys
from urllib.parse import urlparse
from xml.etree import ElementTree as ET

from playwright.sync_api import sync_playwright

from cloud import STATE


def check_timeline(p, checkpoints):
    rows = checkpoints[::-1]
    p.locator('.hero a[href="#timeline"]').click()
    rail = p.get_by_label("Browse saved worlds")
    jump = p.get_by_label("Jump to milestone")
    assert rail.input_value() == "0"
    assert p.get_by_label("Previous milestone", exact=True).is_disabled()
    for i, save in enumerate(rows):
        jump.select_option(str(i))
        assert p.url.endswith("#timeline/" + save["id"])
        assert rail.input_value() == str(i)
        assert (
            p.locator(".replay-entry[aria-current] .replay-story h2").inner_text()
            == save["title"]
        )
        assert (
            p.locator(
                ".replay-entry[aria-current] .replay-photo .picture"
            ).get_attribute("data-image")
            == save["cover"]
        )
        assert p.locator(
            ".replay-entry[aria-current] .replay-rates b"
        ).all_text_contents() == [f"{rate:,}" for _, rate in save["output"]]
        link = p.locator(".replay-entry[aria-current] .replay-story .primary")
        assert link.get_attribute("href") == "#saves/" + save["id"]
    assert p.get_by_label("Next milestone", exact=True).is_disabled()
    rail.press("Home")
    assert p.url.endswith("#timeline/" + rows[0]["id"])
    strip = p.locator(".filmstrip")
    if strip.evaluate("el=>el.scrollWidth > el.clientWidth + 500"):
        strip.hover()
        p.mouse.wheel(420, 0)
        p.wait_for_function(
            "Number(document.querySelector('.replay-chart input').value)>0"
        )
        p.locator(".replay-entry").last.evaluate("el=>el.scrollIntoView()")
        p.wait_for_function("location.hash === '#timeline/' + D.saves[0].id")
        assert abs(p.locator(".replay-nav").bounding_box()["y"]) <= 1
        rail.press("Home")
    if len(rows) > 1:
        rail.press("ArrowRight")
        assert jump.input_value() == "1"
        p.get_by_label("Previous milestone", exact=True).click()
        assert jump.input_value() == "0"
        p.get_by_label("Next milestone", exact=True).click()
        assert jump.input_value() == "1"
    p.reload()
    assert rail.input_value() == str(min(1, len(rows) - 1))
    rail.press("End")
    p.locator(".replay-entry[aria-current] .replay-photo .picture").click()
    assert p.locator("#photo[open] img").get_attribute("src") == rows[-1]["cover"]
    p.keyboard.press("Escape")
    p.locator(".replay-entry[aria-current] .replay-story .primary").click()
    p.wait_for_selector(".checkpoint")
    assert p.url.endswith("#saves/" + rows[-1]["id"])
    print("Verified timeline", len(rows), flush=True)


def preview_launch(p):
    # Browser-only fixtures. Never write simulated campaign data to a snapshot.
    p.evaluate("""() => {
        delete D.launch;
        for(const order of D.elevator)order.delivered=order.goal;
        news();
    }""")
    assert p.locator(".launch-status h2").inner_text() == "Ready for launch"
    assert p.locator(".launch-status a").count() == 0

    # Install the fixture before the application derives its hourly readings.
    def completed(route):
        response = route.fetch()
        script = """<script>
            const source=document.querySelector('#snapshot');
            const fixture=JSON.parse(source.textContent);
            for(const order of fixture.elevator)order.delivered=order.goal;
            const [after,before]=fixture.saves;
            after.paid=before.paid=[500,500,250,100];
            fixture.launch={before:before.id,after:after.id,paidAt:before.at,at:after.at};
            fixture.deliveries=[[before.at-300,[500,500,248,99]],[before.at,before.paid]];
            source.textContent=JSON.stringify(fixture);
        </script>"""
        route.fulfill(
            response=response,
            body=response.text().replace("</body>", script + "</body>"),
        )

    p.route(p.url, completed, times=1)
    p.reload()
    p.wait_for_selector(".launch-status")
    assert p.locator(".launch-status h2").inner_text() == "Phase 4 complete"
    assert p.locator(".launch-status a").evaluate_all(
        "a => a.map(el=>el.hash)"
    ) == p.evaluate("[D.launch.before,D.launch.after].map(id=>'#saves/'+id)")
    assert "in the last hour" not in p.locator(".goals").inner_text()
    p.locator('.goal[href="#operations/pasta"]').click()
    p.wait_for_selector("#op-history-plot svg")
    p.get_by_role("button", name="Final 6 hours").click()
    slider = p.locator("#op-history-plot [role=slider]")
    assert slider.get_attribute("aria-valuemax") == "2"
    slider.press("End")
    assert "100" in p.locator("#op-reading").inner_text()
    p.reload()


def close_from_depth(p, selector, touch=False):
    trigger = p.locator(selector).first
    trigger.evaluate("b=>b.scrollIntoView({block:'center'})")
    p.wait_for_timeout(150)
    y = p.evaluate("scrollY")
    assert y > 100

    def activate(locator):
        if touch:
            locator.tap()
        else:
            locator.click()

    activate(trigger)
    dialog = p.locator("dialog[open]")
    dialog.wait_for()
    assert abs(p.evaluate("scrollY") - y) <= 1
    if dialog.locator(".slide-next").is_visible():
        activate(dialog.locator(".slide-next"))
    activate(dialog.locator('button[aria-label^="Close"]'))
    dialog.wait_for(state="hidden")
    p.wait_for_timeout(150)
    assert abs(p.evaluate("scrollY") - y) <= 1
    assert trigger.evaluate("b=>b===document.activeElement")


def check(url):
    origin = url.rstrip("/")
    errors = []
    with sync_playwright() as api:
        browser = api.chromium.launch(args=["--enable-unsafe-swiftshader"])
        p = browser.new_page(viewport={"width": 1400, "height": 975})
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on(
            "response",
            lambda r: errors.append((r.status, r.url)) if r.status >= 400 else None,
        )
        p.on(
            "request",
            lambda r: (
                errors.append("External request")
                if urlparse(r.url).scheme in ("http", "https")
                and not r.url.startswith(origin + "/")
                else None
            ),
        )
        p.set_default_timeout(14000)
        p.goto(origin + "/")
        p.wait_for_selector("article")
        assert p.locator('link[rel="alternate"]').get_attribute("href") == "feed.xml"
        assert p.locator('#updates a[href="feed.xml"]').is_visible()
        assert p.locator(".watch-tour").is_visible()
        assert p.locator("iframe").count() == 0
        assert p.evaluate("feed.every(r=>slides(r)[1]?.cad && slides(r)[1].src)")
        assert p.evaluate(
            "D.saves.every(s=>slides({...s,j:s,source:'Saves'})[1].src === D.media.cad[s.id])"
        )
        if origin.startswith("https:"):
            assert (
                p.locator('link[rel="canonical"]').get_attribute("href") == origin + "/"
            )
            assert (
                p.locator('meta[property="og:url"]').get_attribute("content")
                == origin + "/"
            )
            preview = p.locator('meta[property="og:image"]').get_attribute("content")
            assert preview.startswith(origin + "/images/") and p.request.get(preview).ok
        feed = p.request.get(origin + "/feed.xml")
        assert feed.ok
        stories = ET.fromstring(feed.body()).findall("channel/item")
        assert len(stories) == int(p.locator("#count").inner_text().split()[0])
        assert len({s.findtext("guid") for s in stories}) == len(stories)
        for item in stories:
            assert '<img src="https://' in item.findtext("description")
            assert "map.html?" in item.findtext("description"), item.findtext("title")
            if origin.startswith("https:"):
                assert item.findtext("link").startswith(
                    (origin + "/#queue/", origin + "/#saves/")
                )
                assert origin + "/images/" in item.findtext("description")
        print("Illustrated updates", len(stories))
        p.screenshot(path=STATE / "desktop.jpg")
        close_from_depth(p, "#feed article:nth-child(5) .picture")
        close_from_depth(p, ".compare .expand")
        phase5 = p.evaluate("D.phase===5")
        if phase5:
            assert "Phase 5" in p.locator(".launch-status h2").inner_text()
            assert p.evaluate("D.jobs.filter(j=>j.id.startsWith('p5-')).length") >= 17
            assert p.evaluate("D.elevator.map(g=>g.goal)") == [1000, 1000, 256, 200]
            p.locator(".tabs button", has_text="Milestones").click()
            assert p.locator("#feed article").count()
            p.locator(".tabs button", has_text="All").click()
        elif origin.startswith("http://127.0.0.1:"):
            preview_launch(p)
            p.locator('nav a[href="#news"]').click()
        route, title = (
            ("servers", "AI Expansion Server")
            if phase5
            else ("rockets", "Thermal Propulsion Rocket")
        )
        p.locator(f'.goal[href="#operations/{route}"]').click()
        p.wait_for_selector("#op-history-plot svg")
        assert title in p.title()
        assert p.locator("#op-feature h2").inner_text() == title
        if p.locator("#op-window").is_visible():
            p.locator("#op-window button").first.click()
            chart = p.locator("#op-history-plot [role=slider]")
            assert int(chart.get_attribute("aria-valuemax")) == p.evaluate(
                "D.deliveries.length"
            )
            chart.press("Home")
            assert chart.get_attribute("aria-valuenow") == "1"
            p.locator("#op-window button").last.click()
            assert (
                p.locator("#op-window button").last.get_attribute("aria-pressed")
                == "true"
            )
            p.locator("#op-window button").first.click()
            assert chart.get_attribute("aria-valuenow") == chart.get_attribute(
                "aria-valuemax"
            )
        p.locator(".op-orders button").filter(has_text="Nuclear Pasta").click()
        assert p.url.endswith("#operations/pasta")
        p.reload()
        p.wait_for_selector("#op-feature h2")
        assert p.locator("#op-feature h2").inner_text() == "Nuclear Pasta"
        p.locator('nav a[href="#news"]').click()
        p.locator(".compare .expand").click()
        big = p.locator("dialog.comparison[open] input")
        big.press("Home")
        assert big.input_value() == "0"
        big.press("ArrowRight")
        assert big.input_value() == "1"
        p.keyboard.press("Escape")
        p.wait_for_function("document.querySelector('.transition input').value === '1'")
        p.locator(".transition input").press("End")
        card = p.locator("article .carousel:has(.slide-next)").first
        p.locator("article .cad-open").first.click()
        assert "CAD ·" in p.locator("#photo[open] small").inner_text()
        p.keyboard.press("ArrowLeft")
        p.keyboard.press("Escape")
        card.locator(".slide-next").click()
        thumb = card.locator(".picture")
        src = thumb.get_attribute("data-image")
        thumb.click()
        modal = p.locator("#photo[open]")
        assert modal.locator("img").get_attribute("src") == src
        modal.locator(".slide-previous").click()
        other = modal.locator("img").get_attribute("src")
        assert other != src and modal.locator("small").inner_text().startswith("1 /")
        modal.locator(".slide-next").click()
        assert modal.locator("img").get_attribute("src") == src
        p.keyboard.press("ArrowLeft")
        assert modal.locator("img").get_attribute("src") == other
        modal.get_by_label("Close image").click()
        assert thumb.get_attribute("data-image") == other
        p.get_by_role("button", name="Saves", exact=True).click()
        p.locator("article h3 a").first.click()
        p.wait_for_selector(".checkpoint")
        checkpoints = p.evaluate(
            "JSON.parse(document.querySelector('#snapshot').textContent).saves"
        )
        assert p.locator(".ledger b").count() == 4 * len(checkpoints)
        assert all(rate > 0 for c in checkpoints for _, rate in c["output"])
        p.locator(".checkpoint .picture").first.click()
        p.keyboard.press("ArrowLeft")
        first = checkpoints[-1]
        count = len(first.get("panels", [])) or len(checkpoints)
        assert modal.locator("small").inner_text().startswith(f"{count} /")
        p.keyboard.press("ArrowRight")
        assert modal.locator("img").get_attribute("src") == first["cover"]
        p.keyboard.press("Escape")
        for entry in checkpoints:
            if not entry.get("panels"):
                continue
            paths = list(
                dict.fromkeys(
                    [entry["cover"], *(panel["src"] for panel in entry["panels"])]
                )
            )
            card = p.locator("#chapter-" + entry["id"] + " .carousel")
            button = card.locator(".picture")
            assert button.get_attribute("data-image") == paths[0]
            button.click()
            for path in paths[1:]:
                modal.locator(".slide-next").click()
                assert modal.locator("img").get_attribute("src") == path
            p.keyboard.press("Escape")
            assert button.get_attribute("data-image") == paths[-1]
            card.locator(".slide-next").click()
            assert button.get_attribute("data-image") == paths[0]
        links = p.locator("a[download]")
        assert links.count() == len(checkpoints) > 0
        for link in links.all():
            path = link.get_attribute("href")
            obj = next(
                c for c in checkpoints if path == f"saves/{c['id']}-{c['sha'][:12]}.sav"
            )
            res = p.request.get(origin + "/" + path)
            assert res.ok and hashlib.sha256(res.body()).hexdigest() == obj["sha"]
            if origin.startswith("https:"):
                assert res.headers.get("content-disposition", "").startswith(
                    "attachment;"
                )
        print("Verified save downloads", len(checkpoints), flush=True)
        p.locator('nav a[href="#news"]').click()
        check_timeline(p, checkpoints)
        p.locator('nav a[href="#how"]').click()
        p.wait_for_selector(".chapter")
        assert p.locator(".chapter").count() == 5
        assert p.locator(".chapter img").evaluate_all(
            "images=>images.every(i=>!i.src.includes('undefined'))"
        )
        p.locator('nav a[href="#news"]').click()
        p.get_by_role("button", name="Completed", exact=True).click()
        while p.locator("#more").is_visible():
            p.locator("#more").click()
        assert p.locator("article").count() == p.locator("article img").count()
        assert (
            p.locator('article:has(a.location[href^="map.html?"])').count()
            == p.locator("article").count()
        )
        for site, view in (
            ("grid8", "coal8"),
            ("leading", "hub"),
            ("power", "utility"),
            ("factory", "base"),
        ):
            p.get_by_label("Build site").select_option(site)
            assert p.locator(f'article a[href="map.html?view={view}"]').count()
        p.get_by_label("Build site").select_option("l2")
        assert p.locator("article").count() > 0
        assert (
            p.locator('article a[href="map.html?plan=l2"]').count()
            == p.locator("article").count()
        )
        p.get_by_label("Search build updates").fill("l2-trial")
        assert p.locator("article").count() == 1
        p.get_by_label("Search build updates").fill("")
        p.get_by_label("Build site").select_option("")
        p.get_by_role("button", name="Discord", exact=True).click()
        assert p.locator("article").count() > 0
        p.locator("article button").first.click()
        assert p.locator("dialog[open]").count() == 1
        p.keyboard.press("Escape")
        p.locator("article h3 a").first.click()
        p.wait_for_selector(".report")
        for item in stories:
            link = item.findtext("link")
            if not link or "Discord" not in [c.text for c in item.findall("category")]:
                continue
            path = "#" + link.split("#", 1)[1]
            p.goto(origin + "/" + path)
            report = p.locator("#report-" + path.rsplit("/", 1)[1])
            report.wait_for()
            assert report.locator("h2").text_content() == item.findtext("title")
            if item.findtext("description").count("<img ") > 1:
                buttons = report.locator(".plates button")
                assert buttons.count() == item.findtext("description").count("<img ")
                for button in buttons.all():
                    button.click()
                    p.wait_for_function(
                        "document.querySelector('dialog[open] img')?.naturalWidth>0"
                    )
                    p.keyboard.press("Escape")
                break
        p.locator('nav a[href="#operations"]').click()
        p.wait_for_selector("#op-history-plot svg")
        p.locator("[data-order]").last.click()
        p.screenshot(path=STATE / "operation-feature.jpg")
        p.locator("#gaps").click()
        p.locator("#gaps").click()
        p.locator("input").fill("Nuclear Pasta")
        p.locator("summary").first.click()
        p.screenshot(path=STATE / "ops.jpg")
        p.locator('nav a[href="#stock"]').click()
        p.wait_for_selector(".shelves")
        p.screenshot(path=STATE / "warehouse.jpg")
        p.locator(".tour .slide-next").click()
        p.locator(".shelves button").first.click()
        assert p.locator("input").input_value()
        p.locator("input").fill("Plastic")
        p.wait_for_selector("a.bay")
        p.locator('nav a[href="#queue"]').click()
        p.wait_for_selector(".order")
        p.locator("input").fill("w1-feed")
        p.locator(".order").first.click()
        p.wait_for_selector(".gallery")
        p.set_viewport_size({"width": 390, "height": 844})
        for view in ("queue", "saves", "how", "operations", "stock", "news"):
            p.locator('nav a[href="#' + view + '"]').click()
            p.wait_for_timeout(200)
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"), view
        p.screenshot(path=STATE / "mobile.jpg")
        phone = browser.new_page(
            viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True
        )
        phone.goto(origin + "/#saves/handoff", timeout=45000)
        close_from_depth(phone, ".checkpoint:nth-of-type(6) .picture", touch=True)
        phone.locator("#chapter-handoff .picture").tap()
        gallery = phone.locator("#photo")
        touch = phone.context.new_cdp_session(phone)
        for event, x in [
            ("touchStart", 320),
            ("touchMove", 250),
            ("touchMove", 200),
            ("touchMove", 114),
            ("touchEnd", 0),
        ]:
            touch.send(
                "Input.dispatchTouchEvent",
                {"type": event, "touchPoints": [{"x": x, "y": 350}] if x else []},
            )
        assert gallery.locator("small").text_content().startswith("2 / ")
        gallery.locator(".slide-next").tap()
        assert gallery.locator("small").text_content().startswith("3 / ")
        gallery.get_by_label("Close image").tap()
        gallery.wait_for(state="hidden")
        phone.locator('#chapter-handoff a[href="#timeline/handoff"]').tap()
        phone.get_by_label("Next milestone", exact=True).tap()
        assert phone.get_by_label("Browse saved worlds").input_value() == "1"
        assert phone.evaluate("document.documentElement.scrollWidth<=innerWidth")
        phone.close()
        p.set_viewport_size({"width": 1280, "height": 800})
        p.goto(origin + "/map.html?plan=c8-accelerator&ppkg=F-C8")
        try:
            p.wait_for_selector("[data-pplan]", timeout=45000)
            p.wait_for_selector('[data-ppkgfly="F-C8"]', timeout=20000)
            assert p.locator("a:has(img)").count() > 0
            p.wait_for_timeout(1500)
            p.screenshot(path=STATE / "map.jpg")
            p.locator("[data-tab=inv]").click()
            p.locator("[data-tab=prod]").click()
            p.locator("[data-tab=plans]").click()
            print("3D plans", p.locator("[data-pplan]").count())
        finally:
            print("Browser errors", errors[:6], flush=True)
        assert not errors
        browser.close()


if __name__ == "__main__":
    check(sys.argv[1])
