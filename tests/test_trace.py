import pytest

from batch_tag.domain.reconcile import DomainError
from batch_tag.domain.trace import (
    add_dispatch,
    add_lot,
    add_run,
    empty_state,
    outstanding,
    report_state,
    seed_state,
    trace_state,
)


def test_seed_trace_verified_and_partial():
    state = seed_state()
    a = trace_state(state, "R-261120-A")
    assert a["status"] == "verified"
    assert len(a["finished"]) == 1
    assert a["finished"][0]["id"] == "F-261122-BREAD"
    assert a["breakpoints"] == []
    c = trace_state(state, "R-261121-C")
    assert c["status"] == "partial"
    assert c["finished"][0]["id"] == "F-261122-CAKE"
    assert c["finished"][0]["dispatch_status"] == "partial"
    assert len(c["breakpoints"]) == 1


def test_unknown_lot_is_no_record_not_error():
    result = trace_state(seed_state(), "R-UNKNOWN")
    assert result["status"] == "no_record"
    assert result["raw"] is None
    assert result["breakpoints"][0]["kind"] == "unknown"


def test_report_rows_carry_blank_values_and_csv_header():
    result = report_state(seed_state(), "R-261121-C")
    assert result["status"] == "partial"
    header = result["artifact"]["content"].splitlines()[0]
    assert header.startswith("raw_lot,raw_item,run_id")
    assert "（空）" in result["artifact"]["content"]
    assert result["sections"][0]["rows"][0][0] == "F-261122-CAKE"


def test_outstanding_counts_seed_gaps():
    gaps = outstanding(seed_state())
    assert gaps["raw_lots"] == 3
    assert gaps["missing_finished"][0]["id"] == "F-261122-CAKE"
    assert gaps["blank_dispatches"][0]["id"] == "D-261123-02"
    assert len(gaps["blank_dispatches"]) == 1


def test_add_lot_duplicate_and_bad_date_are_rejected():
    with pytest.raises(DomainError, match="重复"):
        add_lot(seed_state(), {
            "lot": "R-261120-A", "item": "重复", "received_on": "2026-11-30", "qty": "1",
        })
    with pytest.raises(DomainError, match="YYYY-MM-DD"):
        add_lot(seed_state(), {
            "lot": "R-NEW", "item": "日期错误", "received_on": "2026/11/30", "qty": "1",
        })


def test_add_run_unknown_input_is_rejected():
    with pytest.raises(DomainError, match="不在台账"):
        add_run(seed_state(), {
            "run_id": "M-NEW", "date": "2026-11-30", "input_lot_1": "R-UNKNOWN", "input_qty_1": "1",
            "output_lot": "F-NEW", "output_item": "新成品", "output_qty": "1",
        })


def test_add_run_then_dispatch_closes_gap():
    state = add_run(seed_state(), {
        "run_id": "M-261130-01", "date": "2026-11-30",
        "input_lot_1": "R-261120-A", "input_qty_1": "2", "input_unit": "kg",
        "output_lot": "F-261130-01", "output_item": "测试吐司", "output_qty": "8", "output_unit": "个",
    })
    assert any(run["id"] == "M-261130-01" for run in state["runs"])
    state = add_dispatch(state, {
        "dispatch_id": "D-261130-01", "finished_lot": "F-261130-01", "order": "ORD-NEW",
        "customer": "新客户", "qty": "8", "unit": "个", "shipped_on": "2026-11-30",
    })
    trace = trace_state(state, "R-261120-A")
    assert trace["status"] == "verified"
    assert trace["metrics"][3]["value"] == "0"


def test_blank_state_and_blank_dispatch_are_valid():
    state = empty_state()
    assert trace_state(state, "R-NONE")["status"] == "no_record"
    state = add_lot(state, {
        "lot": "R-BLANK-01", "item": "空白测试", "received_on": "2026-11-30", "qty": "3",
    })
    state = add_run(state, {
        "run_id": "M-BLANK-01", "date": "2026-11-30", "input_lot_1": "R-BLANK-01", "input_qty_1": "3",
        "output_lot": "F-BLANK-01", "output_item": "空白成品", "output_qty": "6",
    })
    state = add_dispatch(state, {"finished_lot": "F-BLANK-01", "order": "", "qty": "0"})
    trace = trace_state(state, "R-BLANK-01")
    assert trace["status"] == "partial"
    assert trace["finished"][0]["dispatch_status"] == "partial"
