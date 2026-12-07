"""无障碍焦点与读屏模块。

六条修复规则（与用户诉求一一对应）：

1. a11y_dom_order       顺序按 DOM 结构：消除正 tabindex，Tab 顺序 = DOM 顺序
2. a11y_trigger_return  返回按触发元素：弹窗关闭后焦点回到打开它的按钮
3. a11y_error_aria      错误按 aria 播报：aria-invalid + aria-describedby + role=alert
4. a11y_select_role     下拉按标准角色：listbox/option，方向键可选择
5. a11y_live_region     更新按 live 区域：aria-live 播报动态加载内容
6. a11y_skip_link       跳过按跳转链接：页面首个可聚焦元素直达主内容区

九个流水线函数：
load / build / render / validate / metrics / audit / fallback / determinism / replay

所有入口均可接收：
- dict：页面规格（spec）
- str：JSON 字符串，或作为 page_id
- int/None：内置演示规格（int 作为确定性种子）
"""

from __future__ import annotations

import copy
import hashlib
import html
import json
from typing import Any

__all__ = [
    "a11y_dom_order",
    "a11y_trigger_return",
    "a11y_error_aria",
    "a11y_select_role",
    "a11y_live_region",
    "a11y_skip_link",
    "load_a11yfocus",
    "build_a11yfocus",
    "render_a11yfocus",
    "validate_a11yfocus",
    "metrics_a11yfocus",
    "audit_a11yfocus",
    "fallback_a11yfocus",
    "determinism_a11yfocus",
    "replay_a11yfocus",
    "DEFAULT_SPEC",
    "SIX_RULES",
]

SIX_RULES = (
    "dom-order",
    "trigger-return",
    "error-aria",
    "select-role",
    "live-region",
    "skip-link",
)

# 内置演示规格：故意保留六类原始缺陷，供 audit 发现、build 修复。
DEFAULT_SPEC: dict[str, Any] = {
    "page_id": "demo",
    "lang": "zh-CN",
    "title": "无障碍表单演示",
    "skip_link": {"target_id": "main-content", "label": "跳到主要内容"},
    "elements": [
        {"id": "username", "tag": "input", "tabindex": 0},
        {"id": "email", "tag": "input", "tabindex": 5},  # 缺陷：正 tabindex 打乱 DOM 顺序
        {"id": "country", "tag": "div", "tabindex": 0, "custom": True},  # 缺陷：自制下拉
        {"id": "open-dialog-btn", "tag": "button", "tabindex": 0},
        {"id": "save", "tag": "button", "tabindex": 0},
    ],
    "form": [
        {
            "id": "username",
            "label": "用户名",
            "type": "text",
            "required": True,
            "value": "",
            "error": "请输入用户名",  # 缺陷：仅视觉标红
        },
        {
            "id": "email",
            "label": "邮箱",
            "type": "email",
            "required": True,
            "value": "not-an-email",
            "error": "邮箱格式不正确",
        },
    ],
    "dialog": {
        "id": "confirm-dialog",
        "title": "请确认",
        "trigger_id": "open-dialog-btn",  # 关闭后焦点须回到此元素
    },
    "select": {
        "id": "country",
        "label": "国家/地区",
        "options": [
            {"value": "cn", "label": "中国"},
            {"value": "us", "label": "美国"},
            {"value": "eu", "label": "欧盟"},
        ],
    },
    "updates": [  # 缺陷：动态内容缺少 live 区域
        {"id": "live-status", "message": "表单已自动保存", "politeness": "polite"},
    ],
}

# 标准 listbox 键盘交互（WAI-ARIA Authoring Practices）。
_SELECT_KEYBOARD: dict[str, str] = {
    "Tab": "进入或离开下拉控件",
    "ArrowDown": "高亮下一个选项",
    "ArrowUp": "高亮上一个选项",
    "Home": "跳到第一个选项",
    "End": "跳到最后一个选项",
    "Enter": "确认当前高亮选项",
    "Escape": "收起下拉，焦点保持在控件上",
}


def _as_spec(arg: Any) -> dict[str, Any]:
    """把任意入参归一化为页面规格 dict。"""
    if isinstance(arg, dict):
        spec = copy.deepcopy(arg)
    elif isinstance(arg, str):
        text = arg.strip()
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict):
            spec = parsed
        else:
            spec = copy.deepcopy(DEFAULT_SPEC)
            spec["page_id"] = text or "demo"
    else:
        # int（确定性种子）/ None / 其他类型：使用内置演示规格
        spec = copy.deepcopy(DEFAULT_SPEC)
        if arg is not None:
            spec["page_id"] = f"{DEFAULT_SPEC['page_id']}-{arg}"

    spec.setdefault("page_id", "demo")
    spec.setdefault("lang", "zh-CN")
    spec.setdefault("title", "无障碍页面")
    spec.setdefault("elements", [])
    spec.setdefault("form", [])
    spec.setdefault("updates", [])
    return spec


# ---------------------------------------------------------------------------
# 六条核心修复规则
# ---------------------------------------------------------------------------

def a11y_dom_order(spec: Any) -> dict[str, Any]:
    """顺序按 DOM 结构：正 tabindex 一律重置为 0，返回 DOM 顺序的焦点序列。"""
    spec = _as_spec(spec)
    nodes: list[dict[str, Any]] = []
    fixes: list[dict[str, Any]] = []

    for element in spec["elements"]:
        node = copy.deepcopy(element)
        raw_tabindex = node.get("tabindex", 0)
        if isinstance(raw_tabindex, int) and raw_tabindex > 0:
            fixes.append(
                {
                    "id": node["id"],
                    "tabindex_from": raw_tabindex,
                    "tabindex_to": 0,
                    "reason": "正 tabindex 让焦点顺序偏离 DOM 结构，重置为 0",
                }
            )
            node["tabindex"] = 0
        nodes.append(node)

    sequence = [n["id"] for n in nodes if n.get("tabindex", 0) != -1]
    return {
        "rule": "dom-order",
        "principle": "焦点顺序跟随 DOM 结构，不使用正 tabindex",
        "order": sequence,
        "nodes": nodes,
        "fixes": fixes,
    }


def a11y_trigger_return(spec: Any) -> dict[str, Any]:
    """返回按触发元素：弹窗打开焦点移入并陷阱化，关闭后焦点回到 trigger。"""
    spec = _as_spec(spec)
    dialog = spec.get("dialog") or {}
    dialog_id = dialog.get("id")
    trigger_id = dialog.get("trigger_id")

    handler = ""
    if dialog_id and trigger_id:
        handler = (
            f"document.getElementById('{dialog_id}').addEventListener('close', "
            f"function () {{ document.getElementById('{trigger_id}').focus(); }});"
        )

    return {
        "rule": "trigger-return",
        "principle": "弹窗打开时焦点移入弹窗，关闭时焦点返回触发元素而非页面顶部",
        "dialog_id": dialog_id,
        "trigger_id": trigger_id,
        "open": {
            "move_focus_to": dialog_id,
            "initial_focus": f"{dialog_id}-first" if dialog_id else None,
            "focus_trap": True,
        },
        "close": {"return_focus_to": trigger_id},
        "handler": handler,
    }


def a11y_error_aria(spec: Any) -> dict[str, Any]:
    """错误按 aria 播报：aria-invalid 标记字段，role=alert 让读屏念出错误。"""
    spec = _as_spec(spec)
    fields: dict[str, Any] = {}

    for field in spec["form"]:
        fid = field["id"]
        attrs: dict[str, str] = {}
        error_id = None
        error_html = ""

        if field.get("required"):
            attrs["aria-required"] = "true"
        if field.get("error"):
            error_id = f"{fid}-error"
            attrs["aria-invalid"] = "true"
            attrs["aria-describedby"] = error_id
            # role="alert" 隐含 aria-live="assertive"，读屏会立即播报
            error_html = (
                f'<p id="{error_id}" role="alert" class="field-error">'
                f"{html.escape(field['error'])}</p>"
            )

        fields[fid] = {
            "label": field.get("label", ""),
            "input_attrs": attrs,
            "error_id": error_id,
            "error_html": error_html,
            "announced_by_screen_reader": bool(field.get("error")),
        }

    return {
        "rule": "error-aria",
        "principle": "错误不能只靠颜色：aria-invalid + aria-describedby + role=alert 三重保障",
        "fields": fields,
    }


def a11y_select_role(spec: Any) -> dict[str, Any]:
    """下拉按标准角色：自制 div 改造为 listbox/option，支持方向键选择。"""
    spec = _as_spec(spec)
    select = spec.get("select") or {}
    sid = select.get("id")
    options = select.get("options", [])

    if not sid:
        return {
            "rule": "select-role",
            "principle": "自定义下拉使用 WAI-ARIA listbox/option 标准角色，方向键可操作",
            "id": None,
            "roles": {"container": "listbox", "option": "option"},
            "keyboard": dict(_SELECT_KEYBOARD),
            "options": [],
            "html": "",
        }

    rendered_options: list[str] = []
    option_meta: list[dict[str, Any]] = []
    for index, option in enumerate(options):
        oid = f"{sid}-opt-{index}"
        selected = "true" if index == 0 else "false"
        rendered_options.append(
            f'<div role="option" id="{oid}" aria-selected="{selected}" '
            f'tabindex="-1" data-value="{html.escape(str(option.get("value", "")))}">'
            f"{html.escape(option.get('label', ''))}</div>"
        )
        option_meta.append({"id": oid, **option})

    listbox_html = (
        f'<div role="listbox" id="{html.escape(str(sid))}" tabindex="0" '
        f'aria-labelledby="{html.escape(str(sid))}-label" '
        f'aria-activedescendant="{html.escape(str(sid))}-opt-0">'
        + "".join(rendered_options)
        + "</div>"
    )

    return {
        "rule": "select-role",
        "principle": "自定义下拉使用 WAI-ARIA listbox/option 标准角色，方向键可操作",
        "id": sid,
        "roles": {"container": "listbox", "option": "option", "labelling": "aria-labelledby"},
        "keyboard": dict(_SELECT_KEYBOARD),
        "options": option_meta,
        "html": listbox_html,
    }


def a11y_live_region(spec: Any) -> dict[str, Any]:
    """更新按 live 区域：动态内容注入 aria-live 容器，读屏自动播报。"""
    spec = _as_spec(spec)
    regions: list[dict[str, Any]] = []

    for update in spec["updates"]:
        uid = update.get("id", "live-region")
        politeness = update.get("politeness", "polite")
        role = "status" if politeness == "polite" else "alert"
        message = update.get("message", "")
        regions.append(
            {
                "id": uid,
                "politeness": politeness,
                "role": role,
                "announcement": message,
                "html": (
                    f'<div id="{html.escape(uid)}" role="{role}" '
                    f'aria-live="{politeness}" aria-atomic="true">'
                    f"{html.escape(message)}</div>"
                ),
            }
        )

    # 即使当前没有更新，也预留一个 polite 状态区承接未来的动态内容
    if not regions:
        regions.append(
            {
                "id": "live-status",
                "politeness": "polite",
                "role": "status",
                "announcement": "",
                "html": '<div id="live-status" role="status" aria-live="polite" aria-atomic="true"></div>',
            }
        )

    return {
        "rule": "live-region",
        "principle": "动态内容写入 aria-live 区域，读屏自动播报，无需抢走焦点",
        "regions": regions,
        "announcements": [r["announcement"] for r in regions if r["announcement"]],
    }


def a11y_skip_link(spec: Any) -> dict[str, Any]:
    """跳过按跳转链接：页面第一个可聚焦元素，锚点跳到主内容区。"""
    spec = _as_spec(spec)
    skip = spec.get("skip_link") or {"target_id": "main-content", "label": "跳到主要内容"}
    target_id = skip.get("target_id", "main-content")
    label = skip.get("label", "跳到主要内容")

    return {
        "rule": "skip-link",
        "principle": "跳转链接是页面第一个可聚焦元素，绕过重复导航直达主内容",
        "target_id": target_id,
        "position": "first-focusable",
        "html": (
            f'<a class="skip-link" href="#{html.escape(target_id)}">'
            f"{html.escape(label)}</a>"
        ),
        "target_html": f'<main id="{html.escape(target_id)}" tabindex="-1">',
    }


# ---------------------------------------------------------------------------
# 流水线函数
# ---------------------------------------------------------------------------

def load_a11yfocus(source: Any) -> dict[str, Any]:
    """加载并归一化页面规格。"""
    return _as_spec(source)


def build_a11yfocus(source: Any) -> dict[str, Any]:
    """对规格应用六条修复规则，产出可渲染的无障碍模型。"""
    spec = load_a11yfocus(source)
    return {
        "spec": spec,
        "dom_order": a11y_dom_order(spec),
        "trigger_return": a11y_trigger_return(spec),
        "error_aria": a11y_error_aria(spec),
        "select_role": a11y_select_role(spec),
        "live_region": a11y_live_region(spec),
        "skip_link": a11y_skip_link(spec),
    }


def render_a11yfocus(model: Any) -> str:
    """把模型渲染为完整的无障碍 HTML 文档。"""
    if not (isinstance(model, dict) and "spec" in model):
        model = build_a11yfocus(model)

    spec = model["spec"]
    parts: list[str] = [
        "<!DOCTYPE html>",
        f'<html lang="{html.escape(spec.get("lang", "zh-CN"))}">',
        "<head>",
        '<meta charset="utf-8">',
        f'<title>{html.escape(spec.get("title", ""))}</title>',
        "<style>",
        ".skip-link{position:absolute;left:-9999px;top:0;padding:.5rem;"
        "background:#000;color:#fff;text-decoration:none}",
        ".skip-link:focus{left:1rem;z-index:10}",
        ".field-error{color:#b00020}",
        "</style>",
        "</head>",
        "<body>",
        # 规则 6：跳转链接必须是 body 后第一个可聚焦元素
        model["skip_link"]["html"],
    ]

    # 规则 5：live 区域紧邻跳转链接，承接动态播报
    for region in model["live_region"]["regions"]:
        parts.append(region["html"])

    # 跳转目标：main 地标 + tabindex=-1 允许编程聚焦
    parts.append(model["skip_link"]["target_html"])
    parts.append(f'<h1>{html.escape(spec.get("title", ""))}</h1>')
    parts.append('<form novalidate>')

    # 规则 3：表单错误的 aria 三件套
    error_map = model["error_aria"]["fields"]
    for field in spec["form"]:
        fid = field["id"]
        info = error_map.get(fid, {})
        attr_string = "".join(
            f' {key}="{html.escape(value)}"'
            for key, value in info.get("input_attrs", {}).items()
        )
        parts.append('<div class="field">')
        parts.append(
            f'<label for="{html.escape(fid)}">{html.escape(field.get("label", ""))}</label>'
        )
        parts.append(
            f'<input id="{html.escape(fid)}" name="{html.escape(fid)}" '
            f'type="{html.escape(field.get("type", "text"))}" '
            f'value="{html.escape(str(field.get("value", "")))}"'
            + (" required" if field.get("required") else "")
            + attr_string
            + ">"
        )
        if info.get("error_html"):
            parts.append(info["error_html"])
        parts.append("</div>")

    # 规则 4：标准 listbox 角色下拉
    rendered_ids = {f["id"] for f in spec["form"]}
    if spec.get("select"):
        select_model = model["select_role"]
        rendered_ids.add(spec["select"]["id"])
        parts.append('<div class="field">')
        parts.append(
            f'<span id="{html.escape(select_model["id"])}-label">'
            f'{html.escape(spec["select"].get("label", ""))}</span>'
        )
        parts.append(select_model["html"])
        parts.append("</div>")

    # 规则 1：其余可聚焦元素严格按 DOM 顺序输出，且不带正 tabindex
    for node in model["dom_order"]["nodes"]:
        if node["id"] in rendered_ids:
            continue
        nid = node["id"]
        tabindex = node.get("tabindex", 0)
        tab_attr = "" if tabindex == 0 else f' tabindex="{tabindex}"'
        parts.append(
            f'<button type="button" id="{html.escape(nid)}"{tab_attr}>'
            f"{html.escape(nid)}</button>"
        )

    parts.append("</form>")
    parts.append("</main>")

    # 规则 2：弹窗 + 关闭后焦点返回触发元素的脚本
    dialog = spec.get("dialog")
    if dialog:
        parts.append(
            f'<div id="{html.escape(dialog["id"])}" role="dialog" aria-modal="true" '
            f'aria-labelledby="{html.escape(dialog["id"])}-title" hidden>'
            f'<h2 id="{html.escape(dialog["id"])}-title">'
            f'{html.escape(dialog.get("title", "弹窗"))}</h2>'
            f'<button type="button" id="{html.escape(dialog["id"])}-close">关闭</button>'
            "</div>"
        )
        parts.append(f"<script>{model['trigger_return']['handler']}</script>")

    parts.append("</body>")
    parts.append("</html>")
    return "\n".join(parts)


def validate_a11yfocus(model: Any) -> list[dict[str, str]]:
    """校验修复后的模型是否满足六条规则；返回问题列表，空列表即通过。"""
    if not (isinstance(model, dict) and "spec" in model):
        model = build_a11yfocus(model)

    spec = model["spec"]
    issues: list[dict[str, str]] = []

    # 规则 1：不得残留正 tabindex
    for node in model["dom_order"]["nodes"]:
        if isinstance(node.get("tabindex"), int) and node["tabindex"] > 0:
            issues.append(
                {
                    "rule": "dom-order",
                    "severity": "high",
                    "message": f"元素 {node['id']} 仍使用正 tabindex",
                }
            )

    # 规则 2：弹窗必须声明关闭后的焦点返回目标
    if spec.get("dialog") and not model["trigger_return"]["close"].get("return_focus_to"):
        issues.append(
            {
                "rule": "trigger-return",
                "severity": "high",
                "message": "弹窗关闭后没有焦点返回目标，焦点会丢失到页面顶部",
            }
        )

    # 规则 3：每个报错字段都要有 aria-invalid / describedby / role=alert
    for fid, info in model["error_aria"]["fields"].items():
        if not info["announced_by_screen_reader"]:
            continue
        attrs = info["input_attrs"]
        if attrs.get("aria-invalid") != "true":
            issues.append(
                {"rule": "error-aria", "severity": "high",
                 "message": f"字段 {fid} 缺少 aria-invalid"}
            )
        if not attrs.get("aria-describedby"):
            issues.append(
                {"rule": "error-aria", "severity": "high",
                 "message": f"字段 {fid} 缺少 aria-describedby 关联错误文本"}
            )
        if 'role="alert"' not in info.get("error_html", ""):
            issues.append(
                {"rule": "error-aria", "severity": "high",
                 "message": f"字段 {fid} 的错误文本缺少 role=alert，读屏不会播报"}
            )

    # 规则 4：下拉必须是 listbox/option 且有方向键映射
    if spec.get("select"):
        select_model = model["select_role"]
        roles = select_model["roles"]
        if roles.get("container") != "listbox" or roles.get("option") != "option":
            issues.append(
                {"rule": "select-role", "severity": "high",
                 "message": "自定义下拉未使用 listbox/option 标准角色"}
            )
        if 'role="option"' not in select_model.get("html", ""):
            issues.append(
                {"rule": "select-role", "severity": "high",
                 "message": "下拉选项缺少 role=option"}
            )
        if "ArrowDown" not in select_model.get("keyboard", {}):
            issues.append(
                {"rule": "select-role", "severity": "high",
                 "message": "下拉缺少方向键键盘交互"}
            )

    # 规则 5：动态更新必须落在 aria-live 区域
    if spec.get("updates") and not model["live_region"]["regions"]:
        issues.append(
            {"rule": "live-region", "severity": "medium",
             "message": "动态内容没有 aria-live 区域，读屏不会提示"}
        )
    for region in model["live_region"]["regions"]:
        if "aria-live" not in region.get("html", ""):
            issues.append(
                {"rule": "live-region", "severity": "medium",
                 "message": f"区域 {region.get('id')} 缺少 aria-live 属性"}
            )

    # 规则 6：跳转链接存在且目标有效
    skip = model["skip_link"]
    if 'class="skip-link"' not in skip.get("html", "") or not skip.get("target_id"):
        issues.append(
            {"rule": "skip-link", "severity": "medium",
             "message": "缺少指向主内容区的跳转链接"}
        )

    return issues


def metrics_a11yfocus(model: Any) -> dict[str, Any]:
    """统计修复规模与违规分布。"""
    if not (isinstance(model, dict) and "spec" in model):
        model = build_a11yfocus(model)

    spec = model["spec"]
    findings = audit_a11yfocus(spec)
    return {
        "focusable_elements": len(model["dom_order"]["order"]),
        "positive_tabindex_removed": len(model["dom_order"]["fixes"]),
        "form_fields": len(spec["form"]),
        "invalid_fields": sum(1 for f in spec["form"] if f.get("error")),
        "errors_announced": sum(
            1 for info in model["error_aria"]["fields"].values()
            if info["announced_by_screen_reader"]
        ),
        "select_options": len(model["select_role"].get("options", [])),
        "live_regions": len(model["live_region"]["regions"]),
        "announcements": len(model["live_region"]["announcements"]),
        "skip_links": 1,
        "violations_found": len(findings),
        "violations_by_rule": {
            rule: sum(1 for finding in findings if finding["rule"] == rule)
            for rule in SIX_RULES
        },
        "validation_issues": len(validate_a11yfocus(model)),
    }


def audit_a11yfocus(source: Any) -> list[dict[str, str]]:
    """审计原始规格中的六类无障碍缺陷（修复前使用）。"""
    spec = _as_spec(source)
    findings: list[dict[str, str]] = []

    for element in spec["elements"]:
        tabindex = element.get("tabindex")
        if isinstance(tabindex, int) and tabindex > 0:
            findings.append(
                {
                    "rule": "dom-order",
                    "severity": "high",
                    "target": element["id"],
                    "message": f"正 tabindex={tabindex} 使焦点顺序偏离 DOM 结构",
                }
            )

    dialog = spec.get("dialog")
    if dialog and not dialog.get("trigger_id"):
        findings.append(
            {
                "rule": "trigger-return",
                "severity": "high",
                "target": dialog.get("id", "dialog"),
                "message": "弹窗缺少 trigger_id，关闭后焦点无法返回触发元素",
            }
        )

    for field in spec["form"]:
        if field.get("error"):
            findings.append(
                {
                    "rule": "error-aria",
                    "severity": "high",
                    "target": field["id"],
                    "message": "错误仅视觉标红，缺少 aria-invalid/aria-describedby/role=alert",
                }
            )

    select = spec.get("select")
    if select and select.get("role") not in ("listbox", "combobox"):
        findings.append(
            {
                "rule": "select-role",
                "severity": "high",
                "target": select.get("id", "select"),
                "message": "自定义下拉缺少 listbox/option 角色，方向键无法选择选项",
            }
        )

    if spec.get("updates") and not spec.get("live_regions"):
        findings.append(
            {
                "rule": "live-region",
                "severity": "medium",
                "target": "dynamic-content",
                "message": "动态加载内容没有 aria-live 区域，读屏不会提示",
            }
        )

    if not spec.get("skip_link"):
        findings.append(
            {
                "rule": "skip-link",
                "severity": "medium",
                "target": "page",
                "message": "缺少跳转链接，键盘用户无法绕过重复导航内容",
            }
        )

    return findings


def fallback_a11yfocus(source: Any) -> dict[str, Any]:
    """无 JS / 无 ARIA 支持时的原生 HTML 降级方案。"""
    spec = _as_spec(source)
    replacements: list[dict[str, str]] = []

    # listbox 降级为原生 <select>，方向键能力由浏览器自带
    if spec.get("select"):
        select = spec["select"]
        options_html = "".join(
            f'<option value="{html.escape(str(opt.get("value", "")))}">'
            f"{html.escape(opt.get('label', ''))}</option>"
            for opt in select.get("options", [])
        )
        replacements.append(
            {
                "rule": "select-role",
                "fallback": "原生 <select> 元素",
                "html": (
                    f'<select id="{html.escape(select["id"])}" '
                    f'name="{html.escape(select["id"])}">{options_html}</select>'
                ),
            }
        )

    # ARIA 报错降级为原生约束校验 + label 关联
    native_fields: list[str] = []
    for field in spec["form"]:
        attrs = [
            f'id="{html.escape(field["id"])}"',
            f'name="{html.escape(field["id"])}"',
            f'type="{html.escape(field.get("type", "text"))}"',
        ]
        if field.get("required"):
            attrs.append("required")
        native_fields.append(
            f'<label for="{html.escape(field["id"])}">'
            f'{html.escape(field.get("label", ""))}</label>'
            f'<input {" ".join(attrs)}>'
        )
    if native_fields:
        replacements.append(
            {
                "rule": "error-aria",
                "fallback": "原生 required/type 约束 + <label> 关联",
                "html": "".join(native_fields),
            }
        )

    # live 区域降级为 noscript 静态摘要
    if spec.get("updates"):
        static_messages = "".join(
            f"<p>{html.escape(update.get('message', ''))}</p>"
            for update in spec["updates"]
        )
        replacements.append(
            {
                "rule": "live-region",
                "fallback": "<noscript> 静态状态摘要",
                "html": f"<noscript>{static_messages}</noscript>",
            }
        )

    # 弹窗降级为原生 <dialog>
    if spec.get("dialog"):
        dialog = spec["dialog"]
        replacements.append(
            {
                "rule": "trigger-return",
                "fallback": "原生 <dialog> showModal()，关闭由浏览器归还焦点",
                "html": f'<dialog id="{html.escape(dialog["id"])}"></dialog>',
            }
        )

    # 跳转链接是纯锚点，本就不需要 JS，原样保留
    replacements.append(
        {
            "rule": "skip-link",
            "fallback": "锚点跳转（无需 JS）",
            "html": a11y_skip_link(spec)["html"],
        }
    )
    replacements.append(
        {
            "rule": "dom-order",
            "fallback": "移除全部 tabindex，依赖原生控件的 DOM 顺序",
            "html": "",
        }
    )

    return {
        "rule": "fallback",
        "principle": "ARIA 不可用时优先使用具备内置语义的原生 HTML 元素",
        "replacements": replacements,
    }


def determinism_a11yfocus(source: Any) -> dict[str, Any]:
    """同一份规格构建并渲染两次，输出必须逐字节一致。"""
    first = render_a11yfocus(build_a11yfocus(source))
    second = render_a11yfocus(build_a11yfocus(source))
    digest = hashlib.sha256(first.encode("utf-8")).hexdigest()
    return {
        "rule": "determinism",
        "deterministic": first == second,
        "sha256": digest,
        "bytes": len(first.encode("utf-8")),
    }


def replay_a11yfocus(source: Any, events: list[str] | None = None) -> dict[str, Any]:
    """回放键盘交互序列，输出焦点轨迹，验证焦点管理是否正确。"""
    spec = load_a11yfocus(source)
    order = a11y_dom_order(spec)["order"]
    select = spec.get("select") or {}
    sid = select.get("id")
    options = select.get("options", [])
    dialog = spec.get("dialog") or {}
    dialog_id = dialog.get("id")
    trigger_id = dialog.get("trigger_id")

    if events is None:
        # 默认脚本：Tab 走到下拉 → 方向键选择 → Tab 走到触发按钮 → 开/关弹窗
        events = []
        if sid and sid in order:
            events.extend(["Tab"] * (order.index(sid) + 1))
            events.extend(["ArrowDown", "ArrowDown", "Enter"])
            if trigger_id and trigger_id in order:
                gap = order.index(trigger_id) - order.index(sid)
                if gap > 0:
                    events.extend(["Tab"] * gap)
                    events.extend(["Enter", "Escape"])
        elif trigger_id and trigger_id in order:
            events.extend(["Tab"] * (order.index(trigger_id) + 1))
            events.extend(["Enter", "Escape"])
        if not events:
            events = ["Tab"] * len(order)

    trail: list[dict[str, Any]] = []
    index = -1
    focus: str | None = None
    active_descendant: str | None = None
    option_index = 0
    in_dialog = False

    def record(event: str) -> None:
        trail.append(
            {
                "event": event,
                "focus": focus,
                "active_descendant": active_descendant,
                "in_dialog": in_dialog,
            }
        )

    for event in events:
        # 弹窗焦点陷阱：Tab 在陷阱内循环，Escape 关闭并归还焦点
        if in_dialog:
            if event == "Escape":
                in_dialog = False
                active_descendant = None
                focus = trigger_id  # 规则 2：返回触发元素
            elif event == "Tab":
                focus = f"{dialog_id}-close"
            record(event)
            continue

        if event in ("Tab", "Shift+Tab"):
            if order:
                step = 1 if event == "Tab" else -1
                index = max(0, min(len(order) - 1, index + step))
                focus = order[index]
            # 进入 listbox 时 aria-activedescendant 初始指向首个选项
            if focus == sid and options:
                option_index = 0
                active_descendant = f"{sid}-opt-0"
            else:
                active_descendant = None
        elif event in ("ArrowDown", "ArrowUp") and options and focus == sid:
            step = 1 if event == "ArrowDown" else -1
            option_index = (option_index + step) % len(options)
            active_descendant = f"{sid}-opt-{option_index}"
        elif event == "Home" and options and focus == sid:
            option_index = 0
            active_descendant = f"{sid}-opt-0"
        elif event == "End" and options and focus == sid:
            option_index = len(options) - 1
            active_descendant = f"{sid}-opt-{option_index}"
        elif event == "Enter":
            if focus == sid and active_descendant:
                pass  # 确认选择，焦点保持在 listbox 上
            elif focus == trigger_id and dialog_id:
                in_dialog = True
                focus = f"{dialog_id}-first"
        elif event == "Escape":
            active_descendant = None

        record(event)

    return {
        "rule": "replay",
        "events": events,
        "trail": trail,
        "final_focus": focus,
        "trigger_returned": any(
            step["event"] == "Escape" and step["focus"] == trigger_id for step in trail
        ),
    }
