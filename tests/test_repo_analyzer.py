"""Unit tests for repo_analyzer AST indexing and cross-platform pass_to_pass filtering."""

from __future__ import annotations

from pathlib import Path

from click_task_factory.repo_analyzer import (
    build_module_inventory,
    select_portable_pass_to_pass,
)


def test_build_module_inventory_indexes_click_classes_and_functions(tmp_path: Path):
    src = tmp_path / "src" / "click"
    src.mkdir(parents=True)
    (src / "sample.py").write_text(
        "class Demo:\n"
        "    def __init__(self):\n"
        "        pass\n"
        "    def run(self):\n"
        "        pass\n"
        "\n"
        "def helper():\n"
        "    pass\n"
        "\n"
        "def _private():\n"
        "    pass\n",
        encoding="utf-8",
    )
    inv = build_module_inventory(tmp_path)
    assert "src/click/sample.py" in inv
    assert inv["src/click/sample.py"]["classes"] == ["Demo"]
    assert "Demo.__init__" in inv["src/click/sample.py"]["methods"]
    assert "Demo.run" in inv["src/click/sample.py"]["methods"]
    assert inv["src/click/sample.py"]["functions"] == ["helper"]


def test_select_portable_pass_to_pass_excludes_platform_guarded_tests(tmp_path: Path):
    tdir = tmp_path / "tests"
    tdir.mkdir(parents=True)
    (tdir / "test_basic.py").write_text(
        "import pytest\n"
        "WIN = True\n\n"
        "def test_portable():\n"
        "    assert True\n\n"
        "@pytest.mark.skipif(WIN, reason='posix only')\n"
        "def test_posix_only():\n"
        "    assert True\n",
        encoding="utf-8",
    )
    selected = select_portable_pass_to_pass(
        tmp_path,
        [
            "tests/test_basic.py::test_portable",
            "tests/test_basic.py::test_posix_only",
        ],
    )
    assert selected == ["tests/test_basic.py::test_portable"]
