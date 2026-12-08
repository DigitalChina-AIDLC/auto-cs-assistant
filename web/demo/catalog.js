/*
 * U6 演示页的身份和车辆清单（catalog.js）。
 * 实现：BR1.1、BR1.2、BR6.1；需求 FR11.3。
 * 内容取自 U2 夹具 cs_ops_v1.json 的 actors 和 vehicles，tests/u6_demo_web/test_catalog.py 防止漂移。
 * 对应约束：NFR4.1（身份只放进请求头，本文件不含任何权限判断）。
 */
"use strict";

const AUTOCS_CATALOG = {
  "actors": [
    {"id": "OW-A1", "role": "owner", "tenant": "A"},
    {"id": "OW-A2", "role": "owner", "tenant": "A"},
    {"id": "CS-A", "role": "agent", "tenant": "A"},
    {"id": "SA-A", "role": "advisor", "tenant": "A"},
    {"id": "OW-B1", "role": "owner", "tenant": "B"}
  ],
  "vehicles": [
    {"vehicle_ref": "V-A01", "tenant": "A", "model": "XX 轿车"},
    {"vehicle_ref": "V-A02", "tenant": "A", "model": "XX 纯电SUV 长续航版"},
    {"vehicle_ref": "V-A04", "tenant": "A", "model": "XX SUV"},
    {"vehicle_ref": "V-A03", "tenant": "A", "model": "XX MPV"},
    {"vehicle_ref": "V-B01", "tenant": "B", "model": "YY 轿车"}
  ]
};

if (typeof module !== "undefined") {
  module.exports = { AUTOCS_CATALOG };
}
