# pairwise-a11y-focus-order

## 领域

应用开发

## 主题

无障碍焦点与读屏

## 说明

顺序按结构、返回按触发、错误按播报。

## 目录

- `web/__init__.py`
- `web/a11yfocus.py`：15 个待实现函数，当前全部抛出 `NotImplementedError`
- `tests/test_a11yfocus.py`：15 个参数化用例
- `conftest.py`：把仓库根目录加入 `sys.path`

## 运行

```bash
python -m pytest -q
```

初始状态：15 个用例全部失败。
