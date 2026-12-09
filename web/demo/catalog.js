/*
 * U6 演示页的身份、画像和车辆清单（catalog.js）。
 * 由 scripts/gen_demo_catalog.py 根据演示夹具 cs_demo_v1.json 生成，请勿手改；
 * tests/u6_demo_web/test_catalog.py 防止漂移。
 * 对应约束：NFR4.1（身份只放进请求头，本文件不含任何权限判断）。
 */
"use strict";

const AUTOCS_CATALOG = {
  "tenants": {
    "A": "XX 汽车 · 华东区域",
    "B": "YY 汽车 · 华南区域"
  },
  "actors": [
    {
      "id": "OW-A1",
      "role": "owner",
      "tenant": "A",
      "display_name": "王女士",
      "profile": {
        "full_name": "王静怡",
        "gender": "女",
        "age": 38,
        "city": "上海市浦东新区",
        "occupation": "外企财务经理",
        "phone_masked": "138****5521",
        "member_level": "金卡会员",
        "owner_since": "2021-03",
        "usage": "家里三台车的主要联系人。轿车每天通勤约 30 公里，纯电 SUV 周末带孩子出游，SUV 偶尔给家人用",
        "preferences": "喜欢文字沟通，着急时希望先给结论再给步骤",
        "history": "2025-12 在浦东服务中心做过 5 万公里保养；冬天轿车电瓶电量常偏低"
      }
    },
    {
      "id": "OW-A2",
      "role": "owner",
      "tenant": "A",
      "display_name": "李先生",
      "profile": {
        "full_name": "李建国",
        "gender": "男",
        "age": 52,
        "city": "上海市闵行区",
        "occupation": "物流公司老板",
        "phone_masked": "139****0817",
        "member_level": "银卡会员",
        "owner_since": "2022-05",
        "usage": "混动 MPV 用于接送客户，每月约 2500 公里",
        "preferences": "注重隐私，没有授权读取车况；希望电话沟通",
        "history": "2026-06 做过 4.5 万公里保养"
      }
    },
    {
      "id": "CS-A",
      "role": "agent",
      "tenant": "A",
      "display_name": "客服 林悦",
      "profile": {
        "full_name": "林悦",
        "gender": "女",
        "age": 27,
        "city": "上海",
        "occupation": "XX 汽车 400 客服中心坐席",
        "team": "华东一组",
        "usage": "处理转人工会话和车主回访",
        "preferences": "不能代车主预约，需要转交服务顾问"
      }
    },
    {
      "id": "SA-A",
      "role": "advisor",
      "tenant": "A",
      "display_name": "服务顾问 何志强",
      "profile": {
        "full_name": "何志强",
        "gender": "男",
        "age": 36,
        "city": "上海",
        "occupation": "浦东服务中心服务顾问",
        "team": "浦东服务中心",
        "usage": "接收预约，提前准备工位和备件"
      }
    },
    {
      "id": "OW-B1",
      "role": "owner",
      "tenant": "B",
      "display_name": "张女士",
      "profile": {
        "full_name": "张敏",
        "gender": "女",
        "age": 33,
        "city": "广东省珠海市香洲区",
        "occupation": "室内设计师",
        "phone_masked": "136****3392",
        "member_level": "普通会员",
        "owner_since": "2024-02",
        "usage": "纯电轿车城市通勤，家里有充电桩",
        "preferences": "喜欢简洁的回答",
        "history": "2025-09 做过首保"
      }
    },
    {
      "id": "OW-A3",
      "role": "owner",
      "tenant": "A",
      "display_name": "陈先生",
      "profile": {
        "full_name": "陈昊",
        "gender": "男",
        "age": 29,
        "city": "上海市杨浦区",
        "occupation": "软件工程师",
        "phone_masked": "177****6045",
        "member_level": "普通会员",
        "owner_since": "2024-08",
        "usage": "新手司机，纯电 SUV 通勤，没有家用充电桩，主要用公共快充",
        "preferences": "爱问充电、续航和车机功能的问题",
        "history": "还没有做过保养"
      }
    },
    {
      "id": "OW-A4",
      "role": "owner",
      "tenant": "A",
      "display_name": "刘女士",
      "profile": {
        "full_name": "刘佳",
        "gender": "女",
        "age": 45,
        "city": "江苏省苏州市工业园区",
        "occupation": "中学老师",
        "phone_masked": "151****2768",
        "member_level": "银卡会员",
        "owner_since": "2019-07",
        "usage": "燃油轿车开了 7 年，主要接送孩子上下学",
        "preferences": "对费用敏感，常问保修范围",
        "history": "2026-03 做过 9 万公里保养；左后轮补过一次胎"
      }
    },
    {
      "id": "OW-A5",
      "role": "owner",
      "tenant": "A",
      "display_name": "赵先生",
      "profile": {
        "full_name": "赵磊",
        "gender": "男",
        "age": 34,
        "city": "上海市松江区",
        "occupation": "网约车司机（兼职）",
        "phone_masked": "186****9310",
        "member_level": "普通会员",
        "owner_since": "2023-01",
        "usage": "SUV 每天跑网约车 8 小时左右，里程增长快",
        "preferences": "关心车能不能继续出车，希望尽快处理",
        "history": "2026-04 做过 7 万公里保养；近期发动机故障灯亮过一次"
      }
    },
    {
      "id": "OW-A6",
      "role": "owner",
      "tenant": "A",
      "display_name": "孙女士",
      "profile": {
        "full_name": "孙晓雯",
        "gender": "女",
        "age": 61,
        "city": "上海市徐汇区",
        "occupation": "退休医生",
        "phone_masked": "135****4476",
        "member_level": "金卡会员",
        "owner_since": "2021-10",
        "usage": "混动 MPV 周末去郊区看望家人，年里程约 8000 公里",
        "preferences": "希望说明通俗易懂，不熟悉车机操作",
        "history": "2026-05 做过 3 万公里保养"
      }
    },
    {
      "id": "OW-A7",
      "role": "owner",
      "tenant": "A",
      "display_name": "周先生",
      "profile": {
        "full_name": "周宇航",
        "gender": "男",
        "age": 41,
        "city": "浙江省杭州市滨江区",
        "occupation": "销售总监",
        "phone_masked": "158****7203",
        "member_level": "金卡会员",
        "owner_since": "2020-06",
        "usage": "两台车：轿车经常跑沪杭高速出差，SUV 停在小区里不常开",
        "preferences": "时间紧，希望一次说清楚",
        "history": "SUV 停放时间长，电瓶亏过电"
      }
    },
    {
      "id": "OW-B2",
      "role": "owner",
      "tenant": "B",
      "display_name": "吴先生",
      "profile": {
        "full_name": "吴志明",
        "gender": "男",
        "age": 47,
        "city": "广东省中山市",
        "occupation": "工厂生产主管",
        "phone_masked": "137****5189",
        "member_level": "普通会员",
        "owner_since": "2023-04",
        "usage": "纯电轿车往返珠海和中山，每天约 90 公里",
        "preferences": "常在电量很低时才想起充电",
        "history": "2025-11 换过一条轮胎"
      }
    },
    {
      "id": "OW-B3",
      "role": "owner",
      "tenant": "B",
      "display_name": "郑女士",
      "profile": {
        "full_name": "郑雅琴",
        "gender": "女",
        "age": 26,
        "city": "广东省珠海市金湾区",
        "occupation": "航空公司乘务员",
        "phone_masked": "189****2054",
        "member_level": "普通会员",
        "owner_since": "2025-06",
        "usage": "新车，排班不固定，车常停在机场停车场",
        "preferences": "注重隐私，没有授权读取车况",
        "history": "还没有做过保养"
      }
    },
    {
      "id": "CS-B",
      "role": "agent",
      "tenant": "B",
      "display_name": "客服 黄敏",
      "profile": {
        "full_name": "黄敏",
        "gender": "女",
        "age": 30,
        "city": "珠海",
        "occupation": "YY 汽车客服中心坐席",
        "team": "华南组",
        "usage": "处理华南区域的转人工会话"
      }
    }
  ],
  "vehicles": [
    {
      "vehicle_ref": "V-A01",
      "tenant": "A",
      "owner_id": "OW-A1",
      "model": "XX 轿车",
      "model_year": 2021,
      "powertrain": "ICE",
      "plate": "沪A·D58K2",
      "color": "珍珠白",
      "nickname": "通勤轿车"
    },
    {
      "vehicle_ref": "V-A02",
      "tenant": "A",
      "owner_id": "OW-A1",
      "model": "XX 纯电SUV 长续航版",
      "model_year": 2023,
      "powertrain": "BEV",
      "plate": "沪AD·F3821",
      "color": "星空蓝",
      "nickname": "家用纯电 SUV"
    },
    {
      "vehicle_ref": "V-A04",
      "tenant": "A",
      "owner_id": "OW-A1",
      "model": "XX SUV",
      "model_year": 2022,
      "powertrain": "ICE",
      "plate": "沪B·7Q2M9",
      "color": "曜石黑",
      "nickname": "备用 SUV"
    },
    {
      "vehicle_ref": "V-A03",
      "tenant": "A",
      "owner_id": "OW-A2",
      "model": "XX MPV",
      "model_year": 2022,
      "powertrain": "HEV",
      "plate": "沪C·L6612",
      "color": "香槟金",
      "nickname": "接待用 MPV"
    },
    {
      "vehicle_ref": "V-B01",
      "tenant": "B",
      "owner_id": "OW-B1",
      "model": "YY 轿车",
      "model_year": 2024,
      "powertrain": "BEV",
      "plate": "粤C·D52T8",
      "color": "雾霾灰",
      "nickname": "通勤纯电轿车"
    },
    {
      "vehicle_ref": "V-A05",
      "tenant": "A",
      "owner_id": "OW-A3",
      "model": "XX 纯电SUV 长续航版",
      "model_year": 2024,
      "powertrain": "BEV",
      "plate": "沪AD·K0927",
      "color": "极光绿",
      "nickname": "通勤纯电 SUV"
    },
    {
      "vehicle_ref": "V-A06",
      "tenant": "A",
      "owner_id": "OW-A4",
      "model": "XX 轿车",
      "model_year": 2019,
      "powertrain": "ICE",
      "plate": "苏E·3H7L5",
      "color": "银灰",
      "nickname": "接送孩子的轿车"
    },
    {
      "vehicle_ref": "V-A07",
      "tenant": "A",
      "owner_id": "OW-A5",
      "model": "XX SUV",
      "model_year": 2023,
      "powertrain": "ICE",
      "plate": "沪A·9R4C6",
      "color": "钛金灰",
      "nickname": "网约车 SUV"
    },
    {
      "vehicle_ref": "V-A08",
      "tenant": "A",
      "owner_id": "OW-A6",
      "model": "XX MPV",
      "model_year": 2021,
      "powertrain": "HEV",
      "plate": "沪A·M2051",
      "color": "月光银",
      "nickname": "家庭出行 MPV"
    },
    {
      "vehicle_ref": "V-A09",
      "tenant": "A",
      "owner_id": "OW-A7",
      "model": "XX 轿车",
      "model_year": 2022,
      "powertrain": "ICE",
      "plate": "浙A·6T8P1",
      "color": "曜石黑",
      "nickname": "出差轿车"
    },
    {
      "vehicle_ref": "V-A10",
      "tenant": "A",
      "owner_id": "OW-A7",
      "model": "XX SUV",
      "model_year": 2020,
      "powertrain": "ICE",
      "plate": "浙A·D3K72",
      "color": "冰川白",
      "nickname": "久停的 SUV"
    },
    {
      "vehicle_ref": "V-B02",
      "tenant": "B",
      "owner_id": "OW-B2",
      "model": "YY 轿车",
      "model_year": 2023,
      "powertrain": "BEV",
      "plate": "粤C·F78Q3",
      "color": "深海蓝",
      "nickname": "跨城通勤纯电轿车"
    },
    {
      "vehicle_ref": "V-B03",
      "tenant": "B",
      "owner_id": "OW-B3",
      "model": "YY 轿车",
      "model_year": 2025,
      "powertrain": "BEV",
      "plate": "粤C·D09M6",
      "color": "樱花粉",
      "nickname": "新车"
    }
  ]
};

if (typeof module !== "undefined") {
  module.exports = { AUTOCS_CATALOG };
}
