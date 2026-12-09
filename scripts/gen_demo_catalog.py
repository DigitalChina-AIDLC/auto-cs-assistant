"""根据演示夹具 cs_demo_v1.json 生成 web/demo/catalog.js。

后端在 AUTOCS_FIXTURE=demo 时使用同一份数据。

python scripts/gen_demo_catalog.py          写出文件
python scripts/gen_demo_catalog.py --check  只检查文件是否与夹具一致（测试也调用 render()）

catalog.js 只放页面展示需要的字段：身份的名称和画像、车辆的车牌、颜色、车型。
权限判断仍然只在后端（NFR4.1），页面不根据这些字段做任何判定。
"""

from __future__ import annotations

import json
import sys
from importlib import resources
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "web" / "demo" / "catalog.js"
ACTOR_FIELDS = ("id", "role", "tenant", "display_name", "profile")
VEHICLE_FIELDS = ("vehicle_ref", "tenant", "owner_id", "model", "model_year", "powertrain",
                  "plate", "color", "nickname")

HEADER = """/*
 * U6 演示页的身份、画像和车辆清单（catalog.js）。
 * 由 scripts/gen_demo_catalog.py 根据演示夹具 cs_demo_v1.json 生成，请勿手改；
 * tests/u6_demo_web/test_catalog.py 防止漂移。
 * 对应约束：NFR4.1（身份只放进请求头，本文件不含任何权限判断）。
 */
"use strict";

"""

FOOTER = """
if (typeof module !== "undefined") {
  module.exports = { AUTOCS_CATALOG };
}
"""


def load_raw() -> dict[str, Any]:
    text = resources.files("autocs_tools").joinpath("data", "cs_demo_v1.json").read_text("utf-8")
    return dict(json.loads(text))


def build_catalog(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "tenants": {t["tenant"]: t["display_name"] for t in raw.get("tenants", [])},
        "actors": [{k: a[k] for k in ACTOR_FIELDS if k in a} for a in raw["actors"]],
        "vehicles": [{k: v[k] for k in VEHICLE_FIELDS if k in v} for v in raw["vehicles"]],
    }


def render(raw: dict[str, Any] | None = None) -> str:
    catalog = build_catalog(load_raw() if raw is None else raw)
    body = json.dumps(catalog, ensure_ascii=False, indent=2)
    return f"{HEADER}const AUTOCS_CATALOG = {body};\n{FOOTER}"


def main(argv: list[str]) -> int:
    text = render()
    if "--check" in argv:
        current = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
        if current != text:
            print("catalog.js 与夹具不一致，请运行 python scripts/gen_demo_catalog.py")
            return 1
        print("catalog.js 与夹具一致")
        return 0
    TARGET.write_text(text, encoding="utf-8", newline="\n")
    print(f"已写出 {TARGET}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
