"""D2：两个独立执行者在真实 SQLite 上竞争同一任务租约。

关键验收不是“版本号冲突”，而是第二个执行者在第一个执行者的模型请求
阻塞期间重新读库，仍然拿不到租约，并且零模型请求。
"""

from __future__ import annotations

import threading

import pytest
from test_review import ReviewModel

from batch_tag.adapters.db import Record, SessionLocal
from batch_tag.app import review_task
from batch_tag.app.service import result_for
from batch_tag.domain.trace import seed_state
from batch_tag.ports.model_client import ModelError

CONFIG = {"base_url": "https://api.example.com/v1", "model": "fake-model", "api_key": "sk-test"}
RUN = {
    "id": "R-261121-C",
    "created_at": "2026-12-04T00:00:00+00:00",
    "result": result_for(seed_state(), "R-261121-C"),
}


def _new_task(key: str) -> dict:
    state = review_task.new_task(RUN, CONFIG, key, "2026-12-04T00:00:00+00:00")
    state, _ = review_task.create_task(state)
    return state


def _save(state: dict, expected: int) -> None:
    review_task.save_task(state, expected)


class BlockingModel(ReviewModel):
    def __init__(self) -> None:
        super().__init__()
        self.entered = threading.Event()
        self.release = threading.Event()
        self.calls = 0

    def plan_trace(self, context, history):
        self.calls += 1
        self.entered.set()
        assert self.release.wait(timeout=10), "测试没有释放阻塞的模型请求"
        return super().plan_trace(context, history)


class FailingModel(ReviewModel):
    def plan_trace(self, context, history):
        raise ModelError("timeout", "模型请求超时")


def test_active_lease_blocks_second_worker_with_zero_model_calls():
    task = _new_task("lease-block")
    model_a = BlockingModel()
    result: dict = {}

    def worker_a() -> None:
        result.update(review_task.drive(dict(task), RUN, model_a, CONFIG, _save))

    thread = threading.Thread(target=worker_a, name="worker-a")
    thread.start()
    assert model_a.entered.wait(timeout=10), "A 没有进入模型请求"

    # B 不共享 A 的进程内状态，重新从数据库读最新版本后再推进。
    fresh = review_task.get_task(task["task_id"])
    assert fresh is not None and fresh["status"] == "running"
    assert fresh["lease_owner"]
    # B 是独立执行者，使用自己的 owner；它不能继承 A 的进程内锁或租约身份。
    with pytest.raises(review_task.TaskConflict):
        review_task.claim_attempt(fresh, _save, owner="worker-b")

    model_a.release.set()
    thread.join(timeout=15)
    assert not thread.is_alive()
    assert result["status"] == "done", result.get("last_error")
    assert model_a.calls >= 1


def test_expired_lease_can_be_taken_over_and_old_owner_write_is_rejected():
    task = _new_task("lease-expire")
    claimed = dict(task)
    review_task.claim_attempt(claimed, _save)
    old_owner = claimed["lease_owner"]
    assert old_owner

    with SessionLocal.begin() as db:
        row = db.get(Record, task["task_id"])
        assert row is not None
        stale = dict(row.result or {})
        stale["lease_until"] = "2000-01-01T00:00:00+00:00"
        row.result = stale

    fresh = review_task.get_task(task["task_id"])
    assert fresh is not None
    taken = dict(fresh)
    review_task.claim_attempt(taken, _save, owner="worker-b")
    assert taken["lease_owner"] != old_owner
    assert taken["attempts"] == 2

    # 旧 owner 即使把 version 对齐，也不能覆盖新租约持有者的运行态任务。
    writeback = dict(taken)
    writeback["lease_owner"] = old_owner
    writeback["_execution_owner"] = old_owner
    writeback["status"] = "running"
    with pytest.raises(review_task.TaskConflict):
        review_task.save_task(writeback, int(taken["version"]))


def test_failed_model_releases_lease_and_cancel_blocks_claim():
    task = _new_task("lease-fail")
    failed = review_task.drive(dict(task), RUN, FailingModel(), CONFIG, _save)
    assert failed["status"] == "paused"
    assert "超时" in failed["last_error"]
    assert int(failed["attempts"]) == 1
    review_task.save_task(failed, int(failed["version"]))

    latest = review_task.get_task(task["task_id"])
    assert latest is not None and latest["status"] == "paused"
    assert not latest.get("lease_owner")
    assert not latest.get("lease_until")
    with pytest.raises(review_task.TaskCancelled):
        review_task.claim_attempt(dict(latest), _save)

    cancelled = review_task.cancel_task(dict(latest), int(latest["version"]))
    assert cancelled["status"] == "cancelled"
    with pytest.raises(review_task.TaskCancelled):
        review_task.claim_attempt(dict(cancelled), _save)


def test_attempts_are_counted_before_each_call_and_budget_stops_before_model():
    task = _new_task("lease-attempts")
    current = dict(task)
    for expected in range(1, review_task.MAX_MODEL_CALLS + 1):
        review_task.claim_attempt(current, _save)
        assert int(current["attempts"]) == expected
        # 同一 owner 续租，模拟上一次调用结束但任务仍由自己推进。
        latest = review_task.get_task(task["task_id"])
        assert latest is not None
        current.update(latest)

    with pytest.raises(review_task.TaskBudget):
        review_task.claim_attempt(current, _save)
