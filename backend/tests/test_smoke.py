import cs_backend
from cs_backend.clock import DEFAULT_NOW, format_iso


def test_package_imports_and_has_version():
    assert cs_backend.__version__


def test_default_clock_is_beijing_time(clock):
    assert format_iso(clock.now()) == "2026-12-03T08:30:00+08:00"
    assert clock.now() == DEFAULT_NOW
