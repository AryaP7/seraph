# C11/C12 — the console's portfolio-import branches, pinned by static analysis.
"""Two defects that a type checker would have caught and the tests did not.

`seraph/dashboard/redesign/app.py::_handle` had, between two mutually
exclusive branches:

    if op == "ws_preview":
        preview = dict(result.get("value") or {})
        preview["quality"] = _import_quality(event.get("body"))
        preview["sectors"] = _import_sectors(event.get("body"))
        # no store assignment: the preview was built and dropped
    ...
    if op == "ws_zerodha":
        ...
        if body:
            s["rd_ws_preview"] = dict(quality=..., sectors=...)
        s["rd_ws_preview"] = preview     # UnboundLocalError, and overwrote
                                         # the dict built one line above

So an uploaded CSV showed no row checks, and a Zerodha broker import raised
`UnboundLocalError` — both on the demo path.

These are control-flow and name-binding faults, so they are pinned the way
such faults are reliably caught: by walking the module's AST. That needs no
Streamlit runtime, no session state and no broker, and it fails deterministically
if either branch regresses. It is a static check and is written as one on
purpose — it asserts the wiring, not the rendered result.
"""
import ast
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "seraph/dashboard/redesign/app.py"


@pytest.fixture(scope="module")
def handle_tree():
    """The `_handle` function's AST."""
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "_handle":
            return node
    pytest.fail("_handle not found in app.py")


def _branch_for(fn, op_name):
    """The `if op == "<op_name>":` body inside `fn`."""
    for node in ast.walk(fn):
        if not isinstance(node, ast.If):
            continue
        test = node.test
        if (isinstance(test, ast.Compare)
                and isinstance(test.left, ast.Name) and test.left.id == "op"
                and len(test.comparators) == 1
                and isinstance(test.comparators[0], ast.Constant)
                and test.comparators[0].value == op_name):
            return node
    return None


def _stores_key(body, key):
    """Does this statement list assign to `s["<key>"]`?"""
    for node in body:
        for sub in ast.walk(node):
            if not isinstance(sub, ast.Assign):
                continue
            for target in sub.targets:
                if (isinstance(target, ast.Subscript)
                        and isinstance(target.value, ast.Name)
                        and target.value.id == "s"
                        and isinstance(target.slice, ast.Constant)
                        and target.slice.value == key):
                    return True
    return False


# ---------------------------------------------- defect 1: preview discarded

def test_the_upload_preview_is_actually_stored(handle_tree):
    """It was computed with quality and sectors, then thrown away."""
    branch = _branch_for(handle_tree, "ws_preview")
    assert branch is not None, 'no `if op == "ws_preview"` branch'
    assert _stores_key(branch.body, "rd_ws_preview"), (
        "the ws_preview branch builds a preview but never stores it, so an "
        "uploaded file shows no row checks")


def test_the_upload_preview_carries_quality_and_sector_checks(handle_tree):
    branch = _branch_for(handle_tree, "ws_preview")
    source = ast.unparse(branch)
    assert "_import_quality" in source
    assert "_import_sectors" in source


# -------------------------------------- defect 2: UnboundLocalError on import

def test_no_branch_reads_preview_without_binding_it(handle_tree):
    """`preview` is bound only under ws_preview; the branches are exclusive.

    Reading it anywhere else is an UnboundLocalError at runtime, which is
    exactly what the Zerodha import did.
    """
    binding = _branch_for(handle_tree, "ws_preview")
    bound_lines = set(range(binding.lineno, (binding.end_lineno or binding.lineno) + 1))

    offenders = []
    for node in ast.walk(handle_tree):
        if (isinstance(node, ast.Name) and node.id == "preview"
                and isinstance(node.ctx, ast.Load)
                and node.lineno not in bound_lines):
            offenders.append(node.lineno)
    assert offenders == [], (
        f"`preview` is read at line(s) {offenders} outside the ws_preview "
        f"branch (lines {min(bound_lines)}-{max(bound_lines)}), which raises "
        f"UnboundLocalError")


def test_the_broker_import_builds_its_preview_from_its_own_csv(handle_tree):
    """A broker import must get the same row checks an upload gets."""
    branch = _branch_for(handle_tree, "ws_zerodha")
    assert branch is not None, 'no `if op == "ws_zerodha"` branch'
    source = ast.unparse(branch)
    assert _stores_key(branch.body, "rd_ws_zerodha")
    assert _stores_key(branch.body, "rd_ws_preview"), (
        "a broker import must populate the preview too")
    assert "_import_quality" in source and "_import_sectors" in source


def test_the_broker_branch_does_not_overwrite_its_own_preview(handle_tree):
    """The stray assignment also clobbered the dict built directly above it."""
    branch = _branch_for(handle_tree, "ws_zerodha")
    assigns = [
        sub for node in branch.body for sub in ast.walk(node)
        if isinstance(sub, ast.Assign)
        and any(isinstance(t, ast.Subscript)
                and isinstance(t.value, ast.Name) and t.value.id == "s"
                and isinstance(t.slice, ast.Constant)
                and t.slice.value == "rd_ws_preview"
                for t in sub.targets)]
    assert len(assigns) == 1, (
        f"rd_ws_preview is assigned {len(assigns)} times in the broker branch; "
        f"a second assignment discards the first")


# ------------------------------------------------------------ module health

def test_the_console_module_still_imports_and_parses():
    """A syntax or import error here replaces the entire dashboard."""
    import importlib

    module = importlib.import_module("seraph.dashboard.redesign.app")
    assert hasattr(module, "_handle")
    assert hasattr(module, "_import_quality")
    assert hasattr(module, "_import_sectors")
