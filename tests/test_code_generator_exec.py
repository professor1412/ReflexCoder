import time

from src.code_generator import CodeGenerator


def test_check_imports_success():
    cg = CodeGenerator()
    ok, err = cg.check_imports("import json")
    assert ok is True
    assert err == ""


def test_check_imports_failure():
    cg = CodeGenerator()
    ok, err = cg.check_imports("import this_module_does_not_exist_xyz")
    assert ok is False
    assert "this_module_does_not_exist_xyz" in err


def test_check_execution_success():
    cg = CodeGenerator()
    ok, err = cg.check_execution("import math", "assert math.sqrt(16) == 4.0")
    assert ok is True
    assert err == ""


def test_check_execution_failure_reports_error():
    cg = CodeGenerator()
    ok, err = cg.check_execution("", "raise ValueError('boom')")
    assert ok is False
    assert "boom" in err


def test_check_execution_enforces_timeout():
    cg = CodeGenerator()
    cg.exec_timeout = 2

    start = time.time()
    ok, err = cg.check_execution("", "while True:\n    pass")
    elapsed = time.time() - start

    assert ok is False
    assert "timed out" in err
    assert elapsed < 5
