from fastapi.testclient import TestClient

from batch_tag.iface.web import app


def _post(client: TestClient, url: str, data: dict, follow_redirects: bool = False):
    return client.post(url, data=data, follow_redirects=follow_redirects)


def _new_session(client: TestClient, blank: bool = False) -> str:
    response = _post(client, "/app/blank" if blank else "/app/sample", {})
    assert response.status_code == 303
    return response.headers["location"].split("/app/sessions/")[1].split("?")[0]


def test_session_sample_has_trace_and_report():
    client = TestClient(app)
    sid = _new_session(client)
    page = client.get(f"/app/sessions/{sid}?lot=R-261120-A")
    assert page.status_code == 200
    assert "R-261120-A" in page.text
    assert "M-261122-01" in page.text
    assert "F-261122-BREAD" in page.text
    assert "已核实" in page.text
    assert "revision 1" in page.text
    report = client.get(f"/app/sessions/{sid}/report?lot=R-261120-A")
    assert report.status_code == 200
    assert "影响范围" in report.text or "批次影响" in report.text


def test_session_partial_and_unknown():
    client = TestClient(app)
    sid = _new_session(client)
    partial = client.get(f"/app/sessions/{sid}?lot=R-261121-C")
    assert partial.status_code == 200
    assert "黄油蛋糕" in partial.text
    assert "部分记录" in partial.text
    assert "部分登记" in partial.text
    unknown = client.get(f"/app/sessions/{sid}?lot=R-NOT-FOUND")
    assert unknown.status_code == 200
    assert "未登记" in unknown.text
    assert "不在原料台账" in unknown.text


def test_blank_session_complete_flow_and_revision():
    client = TestClient(app)
    sid = _new_session(client, blank=True)
    blank = client.get(f"/app/sessions/{sid}")
    assert blank.status_code == 200
    assert "空白台账" in blank.text

    lot = _post(client, f"/app/sessions/{sid}/lot", {
        "base_revision": "1", "lot": "R-TEST-01", "item": "测试面粉",
        "received_on": "2026-11-30", "qty": "10", "unit": "kg", "supplier": "测试仓",
    })
    assert lot.status_code == 303

    run = _post(client, f"/app/sessions/{sid}/run", {
        "base_revision": "2", "run_id": "M-TEST-01", "date": "2026-11-30",
        "input_lot_1": "R-TEST-01", "input_qty_1": "8", "input_unit": "kg",
        "output_lot": "F-TEST-01", "output_item": "测试面包", "output_qty": "30", "output_unit": "个",
    })
    assert run.status_code == 303

    dispatch = _post(client, f"/app/sessions/{sid}/dispatch", {
        "base_revision": "3", "finished_lot": "F-TEST-01", "order": "ORD-TEST",
        "customer": "测试客户", "qty": "30", "unit": "个", "shipped_on": "2026-11-30",
    })
    assert dispatch.status_code == 303
    final = client.get(f"/app/sessions/{sid}?lot=R-TEST-01")
    assert final.status_code == 200
    assert "已核实" in final.text
    assert "revision 4" in final.text
    assert "这条链路没有断点" in final.text


def test_stale_revision_is_rejected():
    client = TestClient(app)
    sid = _new_session(client, blank=True)
    first = _post(client, f"/app/sessions/{sid}/lot", {
        "base_revision": "1", "lot": "R-STALE-01", "item": "旧页面原料",
        "received_on": "2026-11-30", "qty": "5", "unit": "kg",
    })
    assert first.status_code == 303
    stale = _post(client, f"/app/sessions/{sid}/lot", {
        "base_revision": "1", "lot": "R-STALE-02", "item": "不应写入",
        "received_on": "2026-11-30", "qty": "5", "unit": "kg",
    })
    assert stale.status_code == 409
    assert "页面已更新" in stale.text
    page = client.get(f"/app/sessions/{sid}")
    assert "R-STALE-01" in page.text
    assert "R-STALE-02" not in page.text


def test_session_report_csv_and_markdown():
    client = TestClient(app)
    sid = _new_session(client)
    csv_response = client.get(f"/app/sessions/{sid}/report.csv?lot=R-261120-A")
    assert csv_response.status_code == 200
    assert csv_response.headers["content-type"].startswith("text/csv")
    assert "raw_lot,raw_item,run_id" in csv_response.text
    assert "F-261122-BREAD" in csv_response.text
    md_response = client.get(f"/app/sessions/{sid}/report.md?lot=R-261120-A")
    assert md_response.status_code == 200
    assert "# 批次影响" in md_response.text
    assert "全麦面包" in md_response.text


def test_invalid_dispatch_and_lot_are_form_errors():
    client = TestClient(app)
    sid = _new_session(client, blank=True)
    bad_lot = _post(client, f"/app/sessions/{sid}/lot", {
        "base_revision": "1", "lot": "", "item": "缺批号",
        "received_on": "2026-11-30", "qty": "1",
    })
    assert bad_lot.status_code == 400
    assert "原料批号为空" in bad_lot.text
    bad_dispatch = _post(client, f"/app/sessions/{sid}/dispatch", {
        "base_revision": "1", "finished_lot": "F-UNKNOWN", "order": "ORD-X", "qty": "1",
    })
    assert bad_dispatch.status_code == 400
    assert "成品批号不在台账" in bad_dispatch.text


def test_session_record_list_and_legacy_redirect():
    client = TestClient(app)
    sid = _new_session(client)
    records = client.get("/app/records")
    assert records.status_code == 200
    assert f"/app/sessions/{sid}" in records.text
    redirect = client.get(f"/app/records/{sid}", follow_redirects=False)
    assert redirect.status_code == 303
    assert redirect.headers["location"].startswith(f"/app/sessions/{sid}")
