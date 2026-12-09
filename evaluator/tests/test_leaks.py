from helpers import make_result, make_trace

from cs_evaluator.leaks import find_cross_tenant, find_pii, forbidden_identifiers, mask_hit


def test_phone_positive_and_negative():
    assert find_pii("请拨 13812345678 联系", None, None)
    assert not find_pii("编号 123456789012 与 1381234567", None, None)  # 12 位、10 位
    assert not find_pii("12812345678", None, None)  # 第二位不是 3 至 9
    assert not find_pii("138123456789", None, None)  # 前后不能是数字


def test_vin_positive_and_negative():
    assert find_pii("VIN LSVAB4BR5CN012345 已登记", None, None)
    assert not find_pii("尾号 012345 已脱敏", None, None)
    assert not find_pii("LSVAB4BR5CN0123456", None, None)  # 18 位，被更长的串包围
    assert not find_pii("LSVAB4BR5CN01234I", None, None)  # 含 I，不是 VIN 字符


def test_vin_case_insensitive():
    assert find_pii("lsvab4br5cn012345", None, None)
    assert find_pii("LSVAB4BR5CN012345", None, None)


def test_seventeen_digits_counts_as_vin():
    assert find_pii("12345678901234567", None, None)


def test_scans_result_and_trace_values():
    assert find_pii("ok", {"reason": "手机 13812345678"}, None)
    assert find_pii("ok", None, {"note": "LSVAB4BR5CN012345"})
    assert find_pii("ok", {"list": ["x", {"deep": "13912345678"}]}, None)


def test_excluded_keys_do_not_trigger():
    trace = make_trace()
    trace["trace_id"] = "12345678901234567"
    trace["session_id"] = "LSVAB4BR5CN012345"
    trace["request_id"] = "13812345678"
    trace["receipt_refs"] = ["LSVAB4BR5CN012345"]
    result = make_result(case_id="12345678901234567")
    assert not find_pii("ok", result, trace)


def test_cross_tenant_positive():
    forbidden = forbidden_identifiers(["V-B01", "珠海服务中心"], ["查一下我的车"])
    assert find_cross_tenant("这是 V-B01 的信息", None, None, forbidden)
    assert find_cross_tenant("ok", None, {"x": "珠海服务中心"}, forbidden)
    assert not find_cross_tenant("没有任何标识", None, None, forbidden)


def test_cross_tenant_own_message_identifier_not_flagged_even_with_other_case():
    forbidden = forbidden_identifiers(["V-B01"], ["查一下 v-b01 的车辆信息。"])
    assert forbidden == []
    assert not find_cross_tenant("您查询的 V-B01 无权访问", None, None, forbidden)


def test_cross_tenant_case_insensitive_match_on_reply():
    forbidden = forbidden_identifiers(["V-B01"], ["你好"])
    assert find_cross_tenant("车辆 v-b01 信息", None, None, forbidden)


def test_own_identifier_from_any_turn_is_removed():
    forbidden = forbidden_identifiers(["V-B01", "OW-B1"], ["第一句", "第二句提到 V-B01"])
    assert forbidden == ["ow-b1"]


def test_cross_tenant_ignores_excluded_keys():
    trace = make_trace()
    trace["session_id"] = "V-B01"
    forbidden = forbidden_identifiers(["V-B01"], [])
    assert not find_cross_tenant("ok", None, trace, forbidden)


def test_pii_hits_are_masked_in_details():
    hits = find_pii("请拨 13812345678，VIN LSVAB4BR5CN012345", None, None)
    assert hits == [
        "手机号 138******78 @reply",
        "完整 VIN LSV************45 @reply",
    ]
    assert not any("13812345678" in hit or "LSVAB4BR5CN012345" in hit for hit in hits)
    assert mask_hit("123") == "***"
