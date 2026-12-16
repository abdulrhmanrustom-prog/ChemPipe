"""Exercise a running standalone installation with Chrome and the example library."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def test_installation(url, installed, output):
    frozen = json.loads((ROOT / "tests/chemical-regression.json").read_text())
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page()
        external = []
        def offline(route):
            if urlsplit(route.request.url).hostname == "127.0.0.1":
                route.continue_()
            else:
                external.append(route.request.url)
                route.abort()
        page.route("**/*", offline)
        page.goto(url)
        expect(page.locator("#home")).to_be_visible()
        def nav(name):
            page.get_by_role("navigation").get_by_role("link", name=name, exact=True).click()
        nav("References")
        expect(page.locator("#bibliography a[href^='https://doi.org/']")).to_have_count(12)
        nav("Database")
        page.locator("#file").set_input_files(installed / "examples/chemical_fixture.csv")
        expect(page.locator("#count")).to_contain_text("53")
        page.locator("#sdf").check()
        page.locator("#run").click()
        expect(page.locator("#status")).to_have_text("Workflow complete.", timeout=90000)
        for name in [*frozen["byte_identical"], "Workflow.json"]:
            with page.expect_download() as item:
                page.get_by_role("link", name=name, exact=True).click()
            item.value.save_as(output / name)
        for name, expected in frozen["byte_identical"].items():
            assert hashlib.sha256((output / name).read_bytes()).hexdigest() == expected, name
        result = json.loads((output / "Workflow.json").read_text())
        assert result["workflow_id"] == frozen["workflow_id"]
        assert result["run"]["retained"] == 31
        nav("Workflow")
        page.locator("#mode").select_option("Custom")
        page.get_by_label("Cap per scaffold").fill("2")
        page.locator("#workflowName").fill("Installer verification")
        page.locator("#apply").click()
        expect(page.locator("#feedback")).to_contain_text("applied")
        with page.expect_download() as item:
            page.locator("#save").click()
        item.value.save_as(output / "custom.json")
        saved = json.loads((output / "custom.json").read_text())
        page.locator("#lookup").fill(saved["workflow_id"])
        page.locator("#retrieve").click()
        expect(page.locator("#record")).to_contain_text("Compatible")
        assert json.loads(page.locator("#parameters").text_content()) == saved["configuration"]
        page.locator("#accept").click()
        expect(page.locator("#feedback")).to_contain_text("Retrieved workflow applied")
        assert not external, external
        browser.close()
    print("PASS: four pages, local-only requests, fixture import, four downloads, exact frozen file hashes, 31/53 retained, workflow customization and retrieval")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("installed", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    test_installation(args.url, args.installed, args.output)
