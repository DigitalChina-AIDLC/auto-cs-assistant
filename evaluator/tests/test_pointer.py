import pytest

from cs_evaluator.pointer import MISSING, lookup

DOC = {"a": 1, "n": None, "list": [10, 20, {"k": "v"}], "a/b": 2, "m~n": 3, "": 4, "s": "text"}


def test_empty_pointer_is_whole_document():
    assert lookup(DOC, "") is DOC


def test_top_level_key():
    assert lookup(DOC, "/a") == 1


def test_escapes_tilde_one_and_zero():
    assert lookup(DOC, "/a~1b") == 2
    assert lookup(DOC, "/m~0n") == 3
    # "~01" 先还原 ~1 再还原 ~0，得到字面量 "~1"
    assert lookup({"~1": 9}, "/~01") == 9


def test_empty_key_token():
    assert lookup(DOC, "/") == 4


def test_array_index_valid():
    assert lookup(DOC, "/list/0") == 10
    assert lookup(DOC, "/list/2/k") == "v"


@pytest.mark.parametrize("token", ["01", "-", "-1", "x", "1.0", "+1", "٣", "5"])
def test_array_index_invalid_or_out_of_range(token):
    assert lookup(DOC, f"/list/{token}") is MISSING


def test_descending_into_scalar_is_missing():
    assert lookup(DOC, "/a/b") is MISSING
    assert lookup(DOC, "/s/0") is MISSING
    assert lookup(DOC, "/n/x") is MISSING


def test_found_null_differs_from_missing():
    assert lookup(DOC, "/n") is None
    assert lookup(DOC, "/nope") is MISSING
    assert lookup(DOC, "/n") is not MISSING


def test_pointer_without_leading_slash_is_missing():
    assert lookup(DOC, "a") is MISSING


def test_missing_key_in_object():
    assert lookup(DOC, "/list/2/zzz") is MISSING
