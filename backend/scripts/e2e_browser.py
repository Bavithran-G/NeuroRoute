"""Browser end-to-end test of the primary user journey (Playwright, Chromium).
Usage: python scripts/e2e_browser.py [base_url] [screenshot_dir]
Requires the backend running with the built frontend (or the Vite dev server)."""
import re
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "/tmp/nr-shots")
OUT.mkdir(parents=True, exist_ok=True)
errors: list[str] = []


def shot(page, name):
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=False)


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1500, "height": 960})
    page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" and "fonts.g" not in m.text else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))

    page.goto(BASE + "/")
    expect(page.get_by_text("Design, execute and optimise")).to_be_visible()
    shot(page, "01_overview")

    page.goto(BASE + "/new?demo=1")
    expect(page.locator("#req")).to_have_value(re.compile("research paper"))
    expect(page.get_by_text("synthetic_raga_paper.pdf · synthetic sample")).to_be_visible()
    shot(page, "02_new_request")
    page.get_by_role("button", name="Submit request").click()
    page.wait_for_url(re.compile(r"/requests/\d+$"), timeout=15000)
    expect(page.get_by_text("Identified processing steps")).to_be_visible()
    expect(page.get_by_text("Document Analysis").first).to_be_visible()
    shot(page, "03_understanding")

    page.get_by_role("button", name=re.compile("Generate strategies")).first.click()
    page.wait_for_url(re.compile(r"/requests/\d+/strategies$"), timeout=15000)
    expect(page.get_by_test_id("strategy-card")).to_have_count(3)
    expect(page.get_by_test_id("comparison-table")).to_be_visible()
    page.wait_for_timeout(700)
    shot(page, "04_strategy_comparison")
    page.mouse.wheel(0, 900)
    page.wait_for_timeout(300)
    shot(page, "04b_comparison_table")

    # choose the Balanced strategy explicitly (user control)
    card = page.get_by_test_id("strategy-card").filter(has_text="Balanced Analysis")
    card.get_by_role("button", name=re.compile("Inspect")).click()
    page.wait_for_url(re.compile(r"/strategies/\d+$"))
    expect(page.get_by_text("Approval summary")).to_be_visible()
    page.wait_for_timeout(600)
    page.locator(".react-flow__node").filter(has_text="Evidence Validation").click()
    expect(page.get_by_test_id("node-details")).to_be_visible()
    shot(page, "05_graph_inspector")

    page.get_by_text("Drop first-pass evidence for one aspect").click()
    page.get_by_text("Fail primary extractor").click()
    page.get_by_test_id("approve-execute").click()
    page.wait_for_url(re.compile(r"/executions/\d+$"), timeout=15000)
    expect(page.get_by_role("link", name="View results")).to_be_visible(timeout=30000)
    expect(page.get_by_test_id("timeline")).to_contain_text("Replanning")
    page.wait_for_timeout(800)
    shot(page, "06_monitor_final")
    page.get_by_role("button", name="Replay recorded events").click()
    page.wait_for_timeout(2600)
    expect(page.get_by_text(re.compile("Replay of recorded events"))).to_be_visible()
    shot(page, "06b_monitor_replay")
    page.get_by_text("Skip to end").click()

    page.get_by_role("link", name="View results").click()
    page.wait_for_url(re.compile(r"/executions/\d+/results$"))
    expect(page.get_by_text("Main Contributions").first).to_be_visible()
    expect(page.get_by_text("Replanning explanation")).to_be_visible()
    shot(page, "07_results")
    page.get_by_role("tab", name="Execution trace").click()
    expect(page.get_by_test_id("trace-table")).to_be_visible()
    page.get_by_test_id("trace-table").locator("tbody tr").nth(1).click()
    shot(page, "07b_trace")
    page.get_by_role("tab", name="Explainability").click()
    expect(page.get_by_text("Why did NeuroRoute replan?")).to_be_visible()
    shot(page, "07c_explain")

    # second request: data analysis via example card, run High-Accuracy
    page.goto(BASE + "/new")
    page.get_by_role("button", name=re.compile("Analyze this dataset")).click()
    page.get_by_role("button", name="Submit request").click()
    page.wait_for_url(re.compile(r"/requests/\d+$"))
    page.get_by_role("button", name=re.compile("Generate strategies")).first.click()
    page.wait_for_url(re.compile(r"/strategies$"))
    page.get_by_test_id("strategy-card").filter(has_text="High-Accuracy").get_by_role("button", name=re.compile("Inspect")).click()
    page.get_by_test_id("approve-execute").click()
    page.wait_for_url(re.compile(r"/executions/\d+$"))
    page.get_by_role("link", name="View results").click(timeout=30000)
    expect(page.locator(".recharts-surface").first).to_be_visible()
    page.wait_for_timeout(600)
    shot(page, "08_data_results")

    for path, name, marker in [("/history", "09_history", "Execution History"), ("/analytics", "10_analytics", "Execution latency"),
                               ("/registry", "11_registry", "Registered components"), ("/settings", "12_settings", "Provider configuration"), ("/", "13_overview_after", "Recent executions")]:
        page.goto(BASE + path)
        expect(page.get_by_text(marker).first).to_be_visible()
        page.wait_for_timeout(700)
        shot(page, name)

    # mobile layout
    m = browser.new_page(viewport={"width": 390, "height": 844})
    m.goto(BASE + "/")
    m.get_by_role("button", name="Open menu").click()
    expect(m.get_by_role("link", name="Performance Analytics")).to_be_visible()
    m.wait_for_timeout(700)
    m.screenshot(path=str(OUT / "14_mobile_menu.png"))
    browser.close()

print("E2E OK — screenshots in", OUT)
if errors:
    print("Console errors:")
    for e in errors:
        print("  ", e)
