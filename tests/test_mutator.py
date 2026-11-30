"""Unit tests for the AST-based mutation testing engine."""

from __future__ import annotations

from pathlib import Path

from click_task_factory.mutator import discover_ast_mutants, parse_added_lines_by_file


SAMPLE_PATCH = """diff --git a/src/click/demo.py b/src/click/demo.py
index 1111111..2222222 100644
--- a/src/click/demo.py
+++ b/src/click/demo.py
@@ -1,2 +1,7 @@
 def check(x: int) -> int:
+    if x < 0:
+        raise ValueError("negative")
+    if x > 10:
+        return 10
+    return x
"""


def test_parse_added_lines_extracts_exact_python_line_numbers():
    added = parse_added_lines_by_file(SAMPLE_PATCH)
    assert added == {"src/click/demo.py": {2, 3, 4, 5, 6}}


def test_discover_ast_mutants_finds_all_five_feature_categories(tmp_path: Path):
    target = tmp_path / "src" / "click" / "demo.py"
    target.parent.mkdir(parents=True)
    target.write_text(
        "def check(x: int, flag: bool = True) -> int:\n"
        "    if x < 0:\n"
        '        raise ValueError("negative")\n'
        "    if x > 10 and flag is True:\n"
        "        return 10\n"
        "    return x\n",
        encoding="utf-8",
    )
    mutants = discover_ast_mutants(tmp_path, {"src/click/demo.py": {2, 3, 4, 5, 6}})
    categories = {m.category for m in mutants}
    assert categories == {
        "validation-removal",
        "condition-flip",
        "compare-op-flip",
        "boolean-const-flip",
        "return-perturbation",
    }
    for m in mutants:
        assert m.mutated_source != target.read_text(encoding="utf-8")
