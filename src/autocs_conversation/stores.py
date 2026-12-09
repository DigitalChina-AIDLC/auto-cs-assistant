"""门店目录：按车主说的区县或地名找本品牌区域（租户）的服务门店。

数据来自演示夹具 cs_demo_v1.json 的 stores（名称、区县、别名、地址、营业时间、服务项目）。
只返回登录用户所在租户的门店。生产环境应替换为 DMS 门店接口（做成 MCP 工具，同样按租户过滤）。
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

MAX_RESULTS = 3


class StoreDirectory:
    def __init__(self, stores: Iterable[Mapping[str, Any]]) -> None:
        self._stores = [dict(s) for s in stores]

    def tenant_stores(self, tenant: str) -> list[dict[str, Any]]:
        return [s for s in self._stores if s.get("tenant") == tenant]

    def find(self, tenant: str, text: str) -> list[dict[str, Any]]:
        """按区县名或别名匹配；先匹配区县，再匹配别名；最多返回 3 家。"""
        stores = self.tenant_stores(tenant)
        by_district = [s for s in stores if s.get("district") and str(s["district"]) in text]
        by_alias = [
            s for s in stores
            if s not in by_district and any(alias in text for alias in s.get("aliases", []))
        ]
        return (by_district + by_alias)[:MAX_RESULTS]


def format_stores(stores: list[dict[str, Any]]) -> str:
    lines = [f"为您找到附近的 {len(stores)} 家服务门店："]
    for index, store in enumerate(stores, start=1):
        services = "、".join(store.get("services", []))
        line = (
            f"{index}. {store['name']}：{store['address']}；营业时间 {store['hours']}"
            + (f"；可办理 {services}" if services else "")
            + (f"（{store['note']}）" if store.get("note") else "")
            + "。"
        )
        lines.append(line)
    lines.append("需要的话，我可以为您转人工，由服务顾问帮您安排到店时间。")
    return "\n".join(lines)


STORE_LOCATION_TEXT = (
    "请告诉我您在哪个区，或说一个附近的路名、商圈，我按区为您找最近的服务门店。"
)
NO_STORE_TEXT = (
    "这个区域暂时没有找到本品牌的服务门店。您可以换一个附近的区县告诉我，或者转人工，"
    "由客服帮您安排最近的门店。"
)
