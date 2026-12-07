import pytest
import web.a11yfocus as mod

CASES = [
    ("a11y_dom_order", (1,)),
    ("a11y_trigger_return", (1,)),
    ("a11y_error_aria", (1,)),
    ("a11y_select_role", (1,)),
    ("a11y_live_region", (1,)),
    ("a11y_skip_link", (1,)),
    ("load_a11yfocus", (1,)),
    ("build_a11yfocus", (1,)),
    ("render_a11yfocus", (1,)),
    ("validate_a11yfocus", (1,)),
    ("metrics_a11yfocus", (1,)),
    ("audit_a11yfocus", (1,)),
    ("fallback_a11yfocus", (1,)),
    ("determinism_a11yfocus", (1,)),
    ("replay_a11yfocus", (1,)),
]

@pytest.mark.parametrize("fn_name,args", CASES)
def test_contract(fn_name, args):
    fn = getattr(mod, fn_name)
    assert fn(*args) is not None
