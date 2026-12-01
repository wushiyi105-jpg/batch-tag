"""AI 字段草稿：模型只提出候选，保存仍走原校验与正式提交。"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from batch_tag.ports.model_client import ModelClient, ModelError


class Extraction(BaseModel):
    fields: dict[str, Any] = Field(default_factory=dict)
    missing: list[Any] = Field(default_factory=list)
    notes: list[Any] = Field(default_factory=list)


def _missing_text(item: Any) -> str:
    if isinstance(item, dict):
        field = str(item.get("field") or "").strip()
        reason = str(item.get("reason") or "模型未提供").strip()
        return f"{field}：{reason}" if field else reason
    return str(item)


def generate_draft(text: str, client: ModelClient, product_fields: list[dict[str, Any]], model_label: str = "") -> dict[str, Any]:
    if not text.strip():
        raise ModelError("empty_input", "请先粘贴或输入需要提取的文字")
    payload = client.propose_fields(text.strip())
    extraction = Extraction.model_validate(payload)
    allowed = {str(field["name"]): field for field in product_fields}
    fields: dict[str, str] = {}
    proposals: list[dict[str, str]] = []
    missing: list[str] = []
    for name, spec in allowed.items():
        raw = extraction.fields.get(name)
        if raw is None or str(raw).strip() == "":
            missing.append(f"{spec.get('label', name)}：模型未提供，待确认")
            continue
        value = str(raw)[:2000]
        fields[name] = value
        proposals.append({
            "field": name,
            "label": str(spec.get("label", name)),
            "value": value,
            "status": "待确认",
            "source": model_label or "模型输出",
        })
    for item in extraction.missing:
        if isinstance(item, dict):
            field = str(item.get("field") or "").strip()
            if field and field not in allowed:
                continue
        text_item = _missing_text(item)
        if text_item and text_item not in missing:
            missing.append(text_item)
    for note in extraction.notes:
        text_note = str(note).strip()
        if text_note and text_note not in missing:
            missing.append(f"说明：{text_note}")
    summary = f"识别 {len(fields)} 个字段；{len(proposals)} 个候选待核对，{len(missing)} 项缺失。"
    return {
        "fields": fields,
        "field_proposals": proposals,
        "missing": missing,
        "notes": [str(n) for n in extraction.notes],
        "summary": summary,
        "ready": bool(fields),
        "needs_review": True,
        "model_label": model_label,
    }


def generate_trace_draft(
    text: str,
    client: ModelClient,
    target: str,
    targets: dict[str, dict[str, Any]],
    model_label: str = "",
) -> dict[str, Any]:
    """生成追踪台某张表单的候选字段；值只映射到该表单的 name。"""
    spec = targets.get(target)
    if spec is None:
        raise ModelError("target", "未知的追踪台表单类型")
    draft = generate_draft(text, client, spec["fields"], model_label)
    form_values: dict[str, str] = {}
    for item in spec["fields"]:
        value = draft["fields"].get(str(item["name"]))
        if value:
            form_values[str(item["form"])] = value
    draft["target"] = target
    draft["target_label"] = str(spec["label"])
    draft["form_values"] = form_values
    return draft


__all__ = ["generate_draft", "generate_trace_draft", "Extraction"]
