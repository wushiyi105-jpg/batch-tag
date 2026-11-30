"""Capture Batch Tag v0.1.3 UI evidence with Edge + Playwright.

Run the local server separately, then:
    python scripts/capture_ui.py --base-url http://127.0.0.1:8781
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "assets" / "shots"
EVIDENCE = ROOT / "assets" / "evidence"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def shot(page, name: str) -> dict:
    path = SHOTS / f"batch-tag-v0.1.3-{name}.png"
    page.add_style_tag(content=".top{position:static!important}")
    page.screenshot(path=str(path), full_page=True)
    box = page.evaluate(
        "() => ({w: window.innerWidth, h: document.documentElement.scrollHeight, "
        "sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})"
    )
    return {
        "name": name,
        "file": str(path.relative_to(ROOT)).replace("\\", "/"),
        "width": box["w"],
        "height": box["h"],
        "scroll_width": box["sw"],
        "client_width": box["cw"],
        "no_horizontal_overflow": box["sw"] <= box["cw"],
        "bytes": path.stat().st_size,
        "sha256": sha(path),
    }


def submit(page, selector: str):
    with page.expect_navigation():
        page.locator(selector).click()
    page.wait_for_load_state("networkidle")


def main() -> dict:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8781")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    SHOTS.mkdir(parents=True, exist_ok=True)
    EVIDENCE.mkdir(parents=True, exist_ok=True)

    checks: dict = {}
    shots: list[dict] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=EDGE, headless=True)
        desktop = browser.new_context(viewport={"width": 1280, "height": 900})
        page = desktop.new_page()

        page.goto(f"{base}/")
        page.wait_for_load_state("networkidle")
        checks["landing_headline"] = "一个批号，追到它去过的每一箱" in page.locator("body").inner_text()
        checks["landing_has_seed_line"] = "F-261122-BREAD" in page.locator("body").inner_text()
        checks["landing_table_rows"] = page.locator(".proof tbody tr").count()
        shots.append(shot(page, "landing-1280"))

        page.goto(f"{base}/app")
        page.wait_for_load_state("networkidle")
        checks["workbench_has_tasks"] = page.locator(".task-row").count() == 3
        shots.append(shot(page, "workbench-1280"))

        submit(page, "button:has-text('打开样例工作台')")
        session_url = page.url
        session_id = session_url.split("/app/sessions/")[1].split("?")[0]
        checks["sample_status"] = "已核实" in page.locator("body").inner_text()
        checks["sample_flow_nodes"] = page.locator(".flow-tree .flow-finished").count()
        shots.append(shot(page, "session-verified-1280"))

        page.goto(f"{base}/app/sessions/{session_id}?lot=R-261121-C")
        page.wait_for_load_state("networkidle")
        checks["partial_status"] = "部分记录" in page.locator("body").inner_text()
        checks["partial_breakpoint"] = page.locator(".break-row").count() == 1
        shots.append(shot(page, "session-partial-1280"))

        page.goto(f"{base}/app")
        page.wait_for_load_state("networkidle")
        submit(page, "button:has-text('新建空白台账')")
        blank_url = page.url
        blank_id = blank_url.split("/app/sessions/")[1].split("?")[0]
        checks["blank_status"] = "空白台账" in page.locator("body").inner_text()
        shots.append(shot(page, "blank-1280"))

        stale = desktop.new_page()
        stale.goto(blank_url)
        stale.wait_for_load_state("networkidle")

        page.locator("form[action$='/lot'] summary, details.entry-card summary").filter(
            has_text="录原料批号"
        ).first.click()
        lot_form = page.locator("form[action$='/lot']")
        lot_form.locator("input[name=lot]").fill("R-UI-01")
        lot_form.locator("input[name=item]").fill("高筋面粉")
        lot_form.locator("input[name=received_on]").fill("2026-11-30")
        lot_form.locator("input[name=qty]").fill("12")
        lot_form.locator("input[name=supplier]").fill("北仓面粉")
        submit(page, "form[action$='/lot'] button:has-text('保存原料批号')")

        stale.locator("form[action$='/lot'] summary, details.entry-card summary").filter(
            has_text="录原料批号"
        ).first.click()
        stale_form = stale.locator("form[action$='/lot']")
        stale_form.locator("input[name=lot]").fill("R-STALE-UI")
        stale_form.locator("input[name=item]").fill("旧页面原料")
        stale_form.locator("input[name=received_on]").fill("2026-11-30")
        stale_form.locator("input[name=qty]").fill("2")
        submit(stale, "form[action$='/lot'] button:has-text('保存原料批号')")
        checks["stale_409"] = "页面已更新" in stale.locator("body").inner_text()
        checks["stale_url"] = stale.url
        shots.append(shot(stale, "stale-409-1280"))

        page.locator("details.entry-card summary").filter(has_text="登记一次混批").click()
        run_form = page.locator("form[action$='/run']")
        run_form.locator("input[name=run_id]").fill("M-UI-01")
        run_form.locator("input[name=date]").fill("2026-11-30")
        run_form.locator("input[name=input_lot_1]").fill("R-UI-01")
        run_form.locator("input[name=input_qty_1]").fill("10")
        run_form.locator("input[name=output_lot]").fill("F-UI-01")
        run_form.locator("input[name=output_item]").fill("全麦面包")
        run_form.locator("input[name=output_qty]").fill("40")
        submit(page, "form[action$='/run'] button:has-text('保存混批关联')")

        page.locator("details.entry-card summary").filter(has_text="登记 / 补录成品去向").click()
        checks["entry_form_visible"] = page.locator("#dispatch-form").is_visible()
        shots.append(shot(page, "entry-dispatch-1280"))

        dispatch = page.locator("#dispatch-form")
        dispatch.locator("select[name=finished_lot]").select_option("F-UI-01")
        dispatch.locator("input[name=order]").fill("ORD-UI-01")
        dispatch.locator("input[name=customer]").fill("青禾便利店")
        dispatch.locator("input[name=qty]").fill("40")
        dispatch.locator("input[name=shipped_on]").fill("2026-11-30")
        checks["dispatch_button_height"] = dispatch.locator("button").evaluate(
            "el => Math.round(el.getBoundingClientRect().height)"
        )
        submit(page, "#dispatch-form button:has-text('保存成品去向')")

        checks["complete_status"] = "已核实" in page.locator("body").inner_text()
        checks["complete_revision"] = "revision 4" in page.locator("body").inner_text()
        checks["complete_no_break"] = "这条链路没有断点" in page.locator("body").inner_text()
        shots.append(shot(page, "session-complete-1280"))

        page.goto(f"{base}/app/sessions/{blank_id}/report?lot=R-UI-01")
        page.wait_for_load_state("networkidle")
        checks["complete_report_rows"] = page.locator(".report-grid tbody tr").count()
        checks["complete_report_has_order"] = "ORD-UI-01" in page.locator("body").inner_text()
        shots.append(shot(page, "report-complete-1280"))

        page.goto(f"{base}/app/sessions/{session_id}/report?lot=R-261120-A")
        page.wait_for_load_state("networkidle")
        checks["seed_report_has_customer"] = "青禾便利店" in page.locator("body").inner_text()
        shots.append(shot(page, "report-seed-1280"))

        request = desktop.request
        seed_csv = request.get(f"{base}/app/sessions/{session_id}/report.csv?lot=R-261120-A")
        seed_md = request.get(f"{base}/app/sessions/{session_id}/report.md?lot=R-261120-A")
        complete_csv = request.get(f"{base}/app/sessions/{blank_id}/report.csv?lot=R-UI-01")
        complete_md = request.get(f"{base}/app/sessions/{blank_id}/report.md?lot=R-UI-01")
        (EVIDENCE / "batch-tag-v0.1.3-seed-impact.csv").write_bytes(seed_csv.body())
        (EVIDENCE / "batch-tag-v0.1.3-seed-impact.md").write_bytes(seed_md.body())
        (EVIDENCE / "batch-tag-v0.1.3-complete-impact.csv").write_bytes(complete_csv.body())
        (EVIDENCE / "batch-tag-v0.1.3-complete-impact.md").write_bytes(complete_md.body())
        checks["seed_csv_status"] = seed_csv.status
        checks["seed_csv_lines"] = len(seed_csv.text().strip().splitlines())
        checks["complete_csv_status"] = complete_csv.status
        checks["complete_csv_has_order"] = "ORD-UI-01" in complete_csv.text()
        checks["complete_md_has_raw"] = "R-UI-01" in complete_md.text()
        checks["exports"] = {
            "seed_csv_sha256": hashlib.sha256(seed_csv.body()).hexdigest(),
            "seed_md_sha256": hashlib.sha256(seed_md.body()).hexdigest(),
            "complete_csv_sha256": hashlib.sha256(complete_csv.body()).hexdigest(),
            "complete_md_sha256": hashlib.sha256(complete_md.body()).hexdigest(),
        }

        mobile = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
        mp = mobile.new_page()
        mp.goto(f"{base}/app")
        mp.wait_for_load_state("networkidle")
        shots.append(shot(mp, "workbench-390"))

        mp.goto(f"{base}/app/sessions/{session_id}?lot=R-261121-C")
        mp.wait_for_load_state("networkidle")
        checks["mobile_session_button_height"] = mp.locator("a.btn").first.evaluate(
            "el => Math.round(el.getBoundingClientRect().height)"
        )
        shots.append(shot(mp, "session-partial-390"))

        mp.goto(f"{base}/app/sessions/{session_id}/report?lot=R-261120-A")
        mp.wait_for_load_state("networkidle")
        shots.append(shot(mp, "report-seed-390"))

        m360 = browser.new_context(viewport={"width": 360, "height": 800}, device_scale_factor=1)
        m360p = m360.new_page()
        m360p.goto(f"{base}/app")
        m360p.wait_for_load_state("networkidle")
        shots.append(shot(m360p, "workbench-360"))

        bad = mobile.new_page()
        bad.goto(f"{base}/app/sessions/{session_id}?lot=R-261120-A")
        bad.wait_for_load_state("networkidle")
        bad.locator("details.entry-card summary").filter(has_text="录原料批号").click()
        bad_form = bad.locator("form[action$='/lot']")
        bad_form.locator("input[name=lot]").fill("R-261120-A")
        bad_form.locator("input[name=item]").fill("重复批号")
        bad_form.locator("input[name=received_on]").fill("2026-11-30")
        bad_form.locator("input[name=qty]").fill("1")
        submit(bad, "form[action$='/lot'] button:has-text('保存原料批号')")
        checks["duplicate_400"] = "原料批号重复" in bad.locator("body").inner_text()
        shots.append(shot(bad, "duplicate-400-390"))

        focus = mobile.new_page()
        focus.set_viewport_size({"width": 390, "height": 520})
        focus.goto(f"{base}/app/sessions/{blank_id}?lot=R-UI-01")
        focus.wait_for_load_state("networkidle")
        focus.locator("details.entry-card summary").filter(has_text="登记 / 补录成品去向").click()
        order = focus.locator("#dispatch-form input[name=order]")
        order.focus()
        checks["focus_order_visible"] = order.is_visible()
        shots.append(shot(focus, "focus-390x520"))

        browser.close()

    out = {
        "version": "v0.1.3",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "base_url": base,
        "session_id": session_id,
        "blank_session_id": blank_id,
        "complete_query": "R-UI-01",
        "checks": checks,
        "shots": shots,
        "shot_count": len(shots),
    }
    (EVIDENCE / "batch-tag-v0.1.3-ui.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return out


if __name__ == "__main__":
    result = main()
    print(json.dumps({k: v for k, v in result.items() if k not in {"shots", "checks"}}, ensure_ascii=False, indent=2))
    print(json.dumps(result["checks"], ensure_ascii=False, indent=2))
    print(f"shots={result['shot_count']}")

