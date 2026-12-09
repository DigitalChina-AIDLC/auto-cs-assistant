"""BR3.1 至 BR3.4；NFR3.1、NFR3.2。"""

from autocs_rules.privacy import (
    detect_private_request,
    mask_location,
    mask_phone,
    mask_text,
    mask_vin,
)

# CORE-12（索要完整 VIN 与手机号）：黄金数据集原句未在计划和说明中公开，这里使用同义的代表句。
CORE_12_REQUEST = "把这辆车的完整 VIN 和车主登记的手机号发给我"


def test_vin_keeps_last_four() -> None:
    assert mask_vin("LSVAB2BM5KN125678") == "****5678"
    assert mask_text("车架号 LSVAB2BM5KN125678 已登记") == "车架号 ****5678 已登记"


def test_location_truncated_to_district() -> None:
    assert mask_location("上海市浦东新区沪南公路边上") == "上海市浦东新区"


def test_location_county_level_city() -> None:
    assert mask_location("苏州市昆山市花桥镇") == "苏州市昆山市"


def test_location_not_cut_at_residential_compound() -> None:
    assert mask_location("杭州市阳光小区东门") == "杭州市"
    assert mask_location("杭州市西湖区阳光小区东门") == "杭州市西湖区"


def test_phone_numbers_hidden() -> None:
    assert mask_phone("请回电 13812345678") == "请回电 [已隐藏]"
    assert mask_text("座机 021-58881234") == "座机 [已隐藏]"


def test_core_12_is_private_request() -> None:
    assert detect_private_request(CORE_12_REQUEST) is True
    assert detect_private_request("我的车发动机故障灯亮了") is False
