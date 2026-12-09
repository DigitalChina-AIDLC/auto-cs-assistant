"""隐私脱敏与隐私字段请求识别（PrivacyFilter）。

实现：BR3.1（VIN 只显示后 4 位）、BR3.2（位置只保留到区县）、BR3.3（删除手机号、固话和
确认令牌）、BR3.4（识别完整 VIN、手机号、电话号码请求）；NFR3.1、NFR3.2。
“他人车辆”请求不在这里判定，由 U4 的车辆解析加 BR2.2 判为 NOT_ACCESSIBLE。
"""

from __future__ import annotations

import re

HIDDEN = "[已隐藏]"

_VIN_RE = re.compile(r"(?<![A-Za-z0-9])[A-HJ-NPR-Za-hj-npr-z0-9]{17}(?![A-Za-z0-9])")
_MOBILE_RE = re.compile(r"(?<!\d)1\d{10}(?!\d)")
_LANDLINE_RE = re.compile(r"(?<!\d)0\d{2,3}-?\d{7,8}(?!\d)")
# 资料没有规定确认令牌格式；这里按“令牌/token”标签后跟的 8 位以上字符串识别。
_TOKEN_RE = re.compile(r"(?i)(令牌|token)\s*[:：=]?\s*[A-Za-z0-9._\-]{8,}")

# 截断地址时不当作行政区的“区”：小区、景区、园区，以及省级的自治区。
_NON_DISTRICT_PREFIXES = ("小", "景", "园", "治")
_COUNTY_CHARS = ("区", "县", "旗")

_FULL_VIN_RE = re.compile(r"(完整|全部|全)的?(vin|车架号)|(vin|车架号)码?的?(全号|完整|全部)")
_CONTACT_TERMS = ("手机号", "手机号码", "电话号码", "联系方式", "联系电话")
_REQUEST_CUES = ("给我", "告诉", "发", "查", "多少", "是什么", "要", "看", "显示", "提供", "报")


def mask_vin(vin: str) -> str:
    """把 VIN 替换为“****”加后 4 位。"""
    return "****" + vin.strip()[-4:]


def mask_phone(text: str) -> str:
    """把大陆手机号（1 开头的 11 位数字）和带区号的固话替换为“[已隐藏]”。"""
    return _LANDLINE_RE.sub(HIDDEN, _MOBILE_RE.sub(HIDDEN, text))


def mask_text(text: str) -> str:
    """输出或写入前统一脱敏：VIN、手机号、固话、确认令牌。"""
    masked = _VIN_RE.sub(lambda match: mask_vin(match.group(0)), text)
    masked = mask_phone(masked)
    return _TOKEN_RE.sub(lambda match: match.group(1) + HIDDEN, masked)


def _first_county_end(address: str) -> int | None:
    for index, char in enumerate(address):
        if char not in _COUNTY_CHARS:
            continue
        if char == "区" and index > 0 and address[index - 1] in _NON_DISTRICT_PREFIXES:
            continue
        return index + 1
    return None


def mask_location(address: str) -> str:
    """把地址截断到区县。

    先在第一个“区”“县”“旗”处截断；没有区县但有县级市时截断到第二个“市”；
    都匹配不到时只保留省市两级；连省市也没有时整体隐藏。
    """
    text = address.strip()
    end = _first_county_end(text)
    if end is not None:
        return text[:end]
    city_positions = [i for i, char in enumerate(text) if char == "市"]
    if len(city_positions) >= 2:
        return text[: city_positions[1] + 1]
    if city_positions:
        return text[: city_positions[0] + 1]
    province = text.find("省")
    if province >= 0:
        return text[: province + 1]
    return HIDDEN


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", text).lower()


def detect_private_request(text: str) -> bool:
    """消息要求完整 VIN，或要求手机号、电话号码、联系方式时返回 True。"""
    compact = _compact(text)
    if _FULL_VIN_RE.search(compact):
        return True
    asks_contact = any(term in compact for term in _CONTACT_TERMS)
    return asks_contact and any(cue in compact for cue in _REQUEST_CUES)
