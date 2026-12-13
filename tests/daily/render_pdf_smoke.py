"""Render real scripts without publishing, calling TTS, or modifying the catalog."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/daily"))
from publication import check_pdf, pdf_name
from pypdf import PdfReader
from playwright.sync_api import expect, sync_playwright
from build_pages import player


def check_player(d):
    """Check accent switches and saved choices on generated pages, offline."""
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context()
        url = "https://shadow-daily.test/"
        for lv, sc in d["scripts"].items():
            page = context.new_page()
            page.route(url, lambda route: route.fulfill(
                content_type="text/html; charset=utf-8",
                body=player(d["day"], d["date"], lv, sc),
            ))
            page.goto(url)
            us = page.get_by_role("button", name="American")
            uk = page.get_by_role("button", name="British")
            us_panel = page.locator('section[data-acc="US"]')
            uk_panel = page.locator('section[data-acc="UK"]')

            def check(selected, other, visible, hidden):
                expect(selected).to_be_visible()
                expect(other).to_be_visible()
                expect(selected).to_have_attribute("aria-selected", "true")
                expect(other).to_have_attribute("aria-selected", "false")
                expect(visible).to_be_visible()
                expect(hidden).to_be_hidden()
                expect(visible.locator("audio")).to_have_count(3)
                expect(hidden.locator("audio")).to_have_count(3)

            check(us, uk, us_panel, uk_panel)
            uk.click()
            check(uk, us, uk_panel, us_panel)
            page.reload()
            check(uk, us, uk_panel, us_panel)
            us.click()
            check(us, uk, us_panel, uk_panel)
            page.reload()
            check(us, uk, us_panel, uk_panel)
            page.close()
            print(f"L{lv}: both accent buttons remain visible after switches and reloads")
        browser.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--day", type=int, default=20)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    subprocess.run([sys.executable, str(ROOT / "tools/daily/build_worksheets.py"), str(args.day), args.out], check=True)
    d = json.loads((ROOT / f"shadow/daily/d{args.day:03d}/scripts.json").read_text())
    check_player(d)
    for lv, sc in d["scripts"].items():
        path = Path(args.out) / pdf_name(d, lv)
        check_pdf(path)
        reader = PdfReader(path)
        text = " ".join(p.extract_text() or "" for p in reader.pages)
        assert sc["title"] in text, f"L{lv}: missing English title"
        assert sc["title_kr"] in text, f"L{lv}: missing Korean title/font"
        assert d["date"] in text, f"L{lv}: missing publication date"
        assert "Dictation" in text and "Teacher Script" in text, f"L{lv}: missing worksheet sections"
        print(f"L{lv}: {len(reader.pages)} pages, English/Korean titles and worksheet sections verified")


if __name__ == "__main__":
    main()
