"""Capture Batch Tag v0.1.4 AI/settings/UI evidence with Edge + Playwright.

Run against an isolated server whose settings point at scripts/local_openai_stub.py:
    BATCH_TAG_DB=data/ui-v014.db BATCH_TAG_SETTINGS=data/ui-v014-settings.json \
      uv run uvicorn batch_tag.iface.web:app --port 8791
    uv run python scripts/local_openai_stub.py --port 8799 \
      --log assets/evidence/batch-tag-v0.1.4-stub-requests.jsonl
    uv run python scripts/evidence_v014.py --base-url http://127.0.0.1:8791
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
PREFIX = "batch-tag-v0.1.4"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def shot(page, name: str) -> dict:
    path = SHOTS / f"{PREFIX}-{name}.png"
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


def create_blank(page, base: str) -> str:
    page.goto(f"{base}/app")
    page.wait_for_load_state("networkidle")
    submit(page, "button:has-text('新建空白台账')")
    return page.url.split("/app/sessions/")[1].split("?")[0]


def fill_ai(page, target: str, text: str):
    page.locator(".ai-form select[name=target]").select_option(target)
    page.locator(".ai-form textarea[name=text]").fill(text)
    submit(page, ".ai-form button:has-text('提取字段草稿')")
    page.wait_for_load_state("networkidle")


def main() -> dict:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8791")
    parser.add_argument("--stub-url", default="http://127.0.0.1:8799/v1")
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

        page.goto(f"{base}/app/settings/ai")
        page.wait_for_load_state("networkidle")
        checks["settings_initial_unconfigured"] = "未配置完整" in page.locator("body").inner_text()
        shots.append(shot(page, "settings-unconfigured-1280"))

        settings_form = page.locator("form[action='/app/settings/ai']")
        settings_form.locator("input[name=base_url]").fill(args.stub_url)
        settings_form.locator("input[name=model]").fill("local-openai-stub")
        settings_form.locator("input[name=api_key]").fill("sk-local-stub-1234")
        submit(page, "form[action='/app/settings/ai'] button:has-text('保存配置')")
        checks["settings_saved_notice"] = "已保存" in page.locator("body").inner_text()
        checks["settings_key_masked"] = "••••1234" in page.locator("body").inner_text()
        checks["settings_key_not_plain"] = "sk-local-stub-1234" not in page.locator("body").inner_text()
        shots.append(shot(page, "settings-saved-1280"))

        submit(page, "form[action='/app/settings/ai/test'] button:has-text('测试连接')")
        checks["settings_test_ok"] = "通过" in page.locator("body").inner_text()
        shots.append(shot(page, "settings-tested-1280"))

        page.reload()
        page.wait_for_load_state("networkidle")
        checks["settings_persisted_after_refresh"] = "local-openai-stub" in page.locator("body").inner_text()
        checks["settings_persisted_key_mask"] = "••••1234" in page.locator("body").inner_text()

        sid = create_blank(page, base)
        checks["blank_revision_1"] = "revision 1" in page.locator("body").inner_text()

        fill_ai(page, "raw", "2026-12-01 收到原料 R-AI-UI-01，高筋面粉 12kg，供应商北仓面粉。")
        checks["raw_draft_page"] = "R-AI-UI-01" in page.locator("body").inner_text()
        checks["raw_draft_prefilled"] = page.locator("form[action$='/lot'] input[name=lot]").input_value() == "R-AI-UI-01"
        confirm_raw = page.locator("form[action$='/lot'] input[name=confirm_ai]")
        checks["raw_confirm_unchecked"] = not confirm_raw.is_checked()
        shots.append(shot(page, "ai-raw-draft-1280"))

        page.locator("form[action$='/lot'] button:has-text('保存原料批号')").click()
        page.wait_for_timeout(250)
        checks["raw_confirm_required"] = bool(confirm_raw.evaluate("el => el.validationMessage"))
        shots.append(shot(page, "ai-raw-confirm-required-1280"))

        confirm_raw.check()
        submit(page, "form[action$='/lot'] button:has-text('保存原料批号')")
        checks["raw_saved_with_ai"] = "R-AI-UI-01" in page.locator("body").inner_text()
        shots.append(shot(page, "ai-raw-saved-1280"))

        fill_ai(page, "run", "2026-12-01 混批 M-AI-UI-01：投入 R-AI-UI-01 10kg，产出 F-AI-UI-01 全麦面包 40 个。")
        checks["run_draft_prefilled"] = page.locator("form[action$='/run'] input[name=run_id]").input_value() == "M-AI-UI-01"
        checks["run_form_open"] = page.locator("form[action$='/run']").is_visible()
        shots.append(shot(page, "ai-run-draft-1280"))
        page.locator("form[action$='/run'] input[name=confirm_ai]").check()
        submit(page, "form[action$='/run'] button:has-text('保存混批关联')")
        checks["run_saved_with_ai"] = "M-AI-UI-01" in page.locator("body").inner_text()

        fill_ai(page, "dispatch", "F-AI-UI-01 出货 ORD-AI-UI-01，客户青禾便利店，40 个，2026-12-01。")
        checks["dispatch_draft_prefilled"] = page.locator("form[action$='/dispatch'] select[name=finished_lot]").input_value() == "F-AI-UI-01"
        checks["dispatch_customer_prefilled"] = page.locator("form[action$='/dispatch'] input[name=customer]").input_value() == "青禾便利店"
        shots.append(shot(page, "ai-dispatch-draft-1280"))
        page.locator("form[action$='/dispatch'] input[name=confirm_ai]").check()
        submit(page, "form[action$='/dispatch'] button:has-text('保存成品去向')")
        checks["complete_status"] = "已核实" in page.locator("body").inner_text()
        checks["complete_no_break"] = "这条链路没有断点" in page.locator("body").inner_text()
        checks["complete_revision_4"] = "revision 4" in page.locator("body").inner_text()
        shots.append(shot(page, "ai-complete-1280"))

        csv_response = desktop.request.get(f"{base}/app/sessions/{sid}/report.csv?lot=R-AI-UI-01")
        md_response = desktop.request.get(f"{base}/app/sessions/{sid}/report.md?lot=R-AI-UI-01")
        csv_path = EVIDENCE / f"{PREFIX}-ai-impact.csv"
        md_path = EVIDENCE / f"{PREFIX}-ai-impact.md"
        csv_path.write_bytes(csv_response.body())
        md_path.write_bytes(md_response.body())
        checks["csv_status"] = csv_response.status
        checks["csv_has_order"] = "ORD-AI-UI-01" in csv_response.text()
        checks["md_has_chain"] = "M-AI-UI-01" in md_response.text() and "ORD-AI-UI-01" in md_response.text()
        checks["exports"] = {
            "csv_bytes": csv_path.stat().st_size,
            "csv_lines": len(csv_response.text().strip().splitlines()),
            "csv_sha256": sha(csv_path),
            "md_bytes": md_path.stat().st_size,
            "md_sha256": sha(md_path),
        }

        # Stale AI draft: draft at revision 2, another page bumps to 3, old submit must 409.
        stale_sid = create_blank(page, base)
        stale = desktop.new_page()
        stale.goto(f"{base}/app/sessions/{stale_sid}")
        stale.wait_for_load_state("networkidle")
        stale.locator("details.entry-card summary").filter(has_text="录原料批号").click()
        stale_form = stale.locator("form[action$='/lot']")
        stale_form.locator("input[name=lot]").fill("R-STALE-AI-01")
        stale_form.locator("input[name=item]").fill("旧页面原料")
        stale_form.locator("input[name=received_on]").fill("2026-12-01")
        stale_form.locator("input[name=qty]").fill("3")
        submit(stale, "form[action$='/lot'] button:has-text('保存原料批号')")

        fill_ai(stale, "raw", "2026-12-01 收到 R-AI-UI-01，高筋面粉 12kg，供应商北仓面粉。")
        checks["stale_draft_ready"] = "R-AI-UI-01" in stale.locator("body").inner_text()

        bump = desktop.new_page()
        bump.goto(f"{base}/app/sessions/{stale_sid}")
        bump.wait_for_load_state("networkidle")
        bump.locator("details.entry-card summary").filter(has_text="录原料批号").click()
        bump_form = bump.locator("form[action$='/lot']")
        bump_form.locator("input[name=lot]").fill("R-STALE-AI-02")
        bump_form.locator("input[name=item]").fill("并发原料")
        bump_form.locator("input[name=received_on]").fill("2026-12-01")
        bump_form.locator("input[name=qty]").fill("1")
        submit(bump, "form[action$='/lot'] button:has-text('保存原料批号')")

        stale.locator("form[action$='/lot'] input[name=confirm_ai]").check()
        submit(stale, "form[action$='/lot'] button:has-text('保存原料批号')")
        checks["stale_409"] = "页面已更新" in stale.locator("body").inner_text()
        checks["stale_409_revision"] = "（3）" in stale.locator("body").inner_text()
        shots.append(shot(stale, "ai-stale-409-1280"))

        mobile = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
        mp = mobile.new_page()
        mp.goto(f"{base}/app/settings/ai")
        mp.wait_for_load_state("networkidle")
        shots.append(shot(mp, "settings-390"))
        mp.goto(f"{base}/app/sessions/{sid}?lot=R-AI-UI-01")
        mp.wait_for_load_state("networkidle")
        checks["mobile_ai_panel_visible"] = mp.locator(".ai-panel").is_visible()
        shots.append(shot(mp, "session-390"))

        browser.close()

    out = {
        "version": "v0.1.4",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "base_url": base,
        "model_mode": "local_openai_stub",
        "stub_url": args.stub_url,
        "session_id": sid,
        "stale_session_id": stale_sid,
        "checks": checks,
        "shots": shots,
        "shot_count": len(shots),
        "note": "AI 路径使用本地 OpenAI 兼容测试桩（不是语言模型）；外部生产 Key 不可用，未伪称真实模型结果。",
    }
    (EVIDENCE / f"{PREFIX}-ui.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


if __name__ == "__main__":
    result = main()
    print(json.dumps({k: v for k, v in result.items() if k not in {"shots", "checks"}}, ensure_ascii=False, indent=2))
    print(json.dumps(result["checks"], ensure_ascii=False, indent=2))
    print(f"shots={result['shot_count']}")
