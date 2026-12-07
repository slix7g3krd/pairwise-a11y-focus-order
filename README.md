# pairwise-a11y-focus-order

## 领域

应用开发

## 主题

无障碍焦点与读屏

## 说明

顺序按结构、返回按触发、错误按播报。

## 六条修复规则

| 函数 | 规则 | 关键实现 |
| --- | --- | --- |
| `a11y_dom_order` | 顺序按 DOM 结构 | 正 `tabindex` 重置为 0，焦点序列严格等于 DOM 顺序 |
| `a11y_trigger_return` | 返回按触发元素 | 弹窗打开焦点移入并陷阱化，关闭时 `focus()` 归还触发按钮 |
| `a11y_error_aria` | 错误按 aria 播报 | `aria-invalid` + `aria-describedby` 关联，错误文本 `role="alert"` |
| `a11y_select_role` | 下拉按标准角色 | `listbox`/`option` + `aria-activedescendant`，方向键/Home/End/Enter/Escape |
| `a11y_live_region` | 更新按 live 区域 | `aria-live`（polite→role=status，assertive→role=alert）+ `aria-atomic` |
| `a11y_skip_link` | 跳过按跳转链接 | body 后第一个可聚焦锚点，目标 `<main tabindex="-1">` |

## 流水线函数

- `load_a11yfocus(source)`：归一化入参（dict / JSON 字符串 / 内置演示规格）
- `build_a11yfocus(source)`：应用六条规则，产出可渲染模型
- `render_a11yfocus(model)`：渲染完整无障碍 HTML 文档
- `validate_a11yfocus(model)`：按六规则校验模型，返回问题列表（空列表即通过）
- `metrics_a11yfocus(model)`：修复规模与违规分布指标
- `audit_a11yfocus(source)`：审计**修复前**原始规格的六类缺陷
- `fallback_a11yfocus(source)`：无 JS/ARIA 时的原生 HTML 降级（原生 `<select>`、`<dialog>`、`<noscript>` 等）
- `determinism_a11yfocus(source)`：两次构建渲染逐字节比对，附 SHA-256
- `replay_a11yfocus(source, events=None)`：键盘事件回放，输出焦点轨迹并验证弹窗焦点归还

所有入口均返回非 None；可接受 dict、JSON 字符串、int/None（内置演示规格，int 作确定性种子）。

## 目录

- `web/__init__.py`
- `web/a11yfocus.py`：15 个函数的实现
- `tests/test_a11yfocus.py`：15 个参数化用例
- `conftest.py`：把仓库根目录加入 `sys.path`

## 运行

```bash
python -m pytest -q
```
