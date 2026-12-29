# -*- coding: utf-8 -*-
"""飞书交互卡片（Interactive Card）构建器。"""

from typing import Any, Dict, List, Optional

from app.services.feishu_integration.constants import SCENARIO_LABELS


def _kv_fields(items: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    fields = []
    for item in items:
        label = item.get("label") or ""
        value = item.get("value") or "-"
        fields.append(
            {
                "is_short": True,
                "text": {
                    "tag": "lark_md",
                    "content": f"**{label}**\n{value}",
                },
            }
        )
    return fields


def build_interactive_card(
    *,
    scenario: str,
    title: str,
    summary: str,
    fields: Optional[List[Dict[str, str]]] = None,
    link_url: Optional[str] = None,
    link_text: str = "打开详情",
    header_template: str = "blue",
) -> Dict[str, Any]:
    """构建飞书 interactive 消息卡片。"""
    scenario_label = SCENARIO_LABELS.get(scenario, scenario)
    elements: List[Dict[str, Any]] = [
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": summary or "",
            },
        }
    ]
    if fields:
        elements.append({"tag": "div", "fields": _kv_fields(fields)})
    if link_url:
        elements.append(
            {
                "tag": "action",
                "actions": [
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": link_text},
                        "type": "primary",
                        "url": link_url,
                    }
                ],
            }
        )
    elements.append(
        {
            "tag": "note",
            "elements": [
                {
                    "tag": "plain_text",
                    "content": f"场景：{scenario_label} | 非标自动化 PMS",
                }
            ],
        }
    )
    return {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "title": {"tag": "plain_text", "content": title},
                "template": header_template,
            },
            "elements": elements,
        },
    }


def build_approval_todo_card(
    *,
    title: str,
    content: str,
    instance_id: Optional[Any] = None,
    task_id: Optional[Any] = None,
    applicant: Optional[str] = None,
    link_url: Optional[str] = None,
) -> Dict[str, Any]:
    fields = [
        {"label": "审批单号", "value": str(instance_id or "-")},
        {"label": "任务ID", "value": str(task_id or "-")},
        {"label": "申请人", "value": applicant or "-"},
    ]
    return build_interactive_card(
        scenario="approval_todo",
        title=title or "审批待办",
        summary=content or "您有一条待审批事项，请及时处理。",
        fields=fields,
        link_url=link_url,
        link_text="去审批",
        header_template="orange",
    )


def build_project_overdue_card(
    *,
    project_code: Optional[str] = None,
    project_name: Optional[str] = None,
    stage: Optional[str] = None,
    days_overdue: Optional[Any] = None,
    owner: Optional[str] = None,
    link_url: Optional[str] = None,
    content: Optional[str] = None,
) -> Dict[str, Any]:
    fields = [
        {"label": "项目编码", "value": project_code or "-"},
        {"label": "项目名称", "value": project_name or "-"},
        {"label": "当前阶段", "value": stage or "-"},
        {"label": "超期天数", "value": str(days_overdue if days_overdue is not None else "-")},
        {"label": "责任人", "value": owner or "-"},
    ]
    return build_interactive_card(
        scenario="project_overdue",
        title=f"项目超期预警：{project_code or project_name or ''}".strip("："),
        summary=content or "项目进度已超期，请关注风险并推进。",
        fields=fields,
        link_url=link_url,
        link_text="查看项目",
        header_template="red",
    )


def build_acceptance_payment_card(
    *,
    project_code: Optional[str] = None,
    project_name: Optional[str] = None,
    acceptance_type: Optional[str] = None,
    amount: Optional[Any] = None,
    due_date: Optional[str] = None,
    customer: Optional[str] = None,
    link_url: Optional[str] = None,
    content: Optional[str] = None,
) -> Dict[str, Any]:
    fields = [
        {"label": "项目编码", "value": project_code or "-"},
        {"label": "项目名称", "value": project_name or "-"},
        {"label": "验收类型", "value": acceptance_type or "终验"},
        {"label": "催办金额", "value": str(amount if amount is not None else "-")},
        {"label": "约定日期", "value": due_date or "-"},
        {"label": "客户", "value": customer or "-"},
    ]
    return build_interactive_card(
        scenario="acceptance_payment",
        title="终验/尾款催办",
        summary=content or "请跟进终验签署或尾款回笼。",
        fields=fields,
        link_url=link_url,
        link_text="打开催办",
        header_template="wathet",
    )


def build_ipo_control_card(
    *,
    control_code: Optional[str] = None,
    module: Optional[str] = None,
    message: Optional[str] = None,
    actor: Optional[str] = None,
    link_url: Optional[str] = None,
) -> Dict[str, Any]:
    fields = [
        {"label": "内控编码", "value": control_code or "-"},
        {"label": "业务模块", "value": module or "-"},
        {"label": "操作人", "value": actor or "-"},
    ]
    return build_interactive_card(
        scenario="ipo_control",
        title="IPO 内控拦截提醒",
        summary=message or "业务操作触发内控硬门禁，已被拦截。",
        fields=fields,
        link_url=link_url,
        link_text="查看内控说明",
        header_template="violet",
    )


SCENARIO_BUILDERS = {
    "approval_todo": build_approval_todo_card,
    "project_overdue": build_project_overdue_card,
    "acceptance_payment": build_acceptance_payment_card,
    "ipo_control": build_ipo_control_card,
}


def build_card_for_scenario(scenario: str, context: Dict[str, Any]) -> Dict[str, Any]:
    import inspect

    builder = SCENARIO_BUILDERS.get(scenario)
    if builder:
        allowed = set(inspect.signature(builder).parameters.keys())
        kwargs = {
            k: v
            for k, v in context.items()
            if k != "scenario" and k in allowed
        }
        return builder(**kwargs)
    return build_interactive_card(
        scenario=scenario,
        title=context.get("title") or "飞书通知",
        summary=context.get("content") or context.get("summary") or "",
        fields=context.get("fields"),
        link_url=context.get("link_url"),
    )
