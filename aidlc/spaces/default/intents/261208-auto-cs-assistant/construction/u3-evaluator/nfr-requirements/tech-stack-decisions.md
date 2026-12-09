# 技术栈决定：U3 u3-evaluator

依据：`inception/units-generation/unit-of-work.md`（U3 用 Python 实现，U1 的地址通过参数或环境变量配置，断言逻辑要有单元测试）、`inception/domain-design/decisions.md`（ADR-005：经 HTTP 运行，不导入 U1 代码）、`inception/requirements-analysis/requirements.md`（NFR3、NFR6）、本单元的 `performance-requirements.md`、`security-requirements.md`、`reliability-requirements.md`。本阶段没有向你提问，下面前三项来自已有决定，后几项是本单元自己的选择，你可以在审批时提出不同意见。

| 项目 | 选择 | 理由 | 对应要求 |
|---|---|---|---|
| 语言与版本 | Python 3.11 及以上 | 需求约束为 Python（Q4），版本与 U1 一致，同一个环境即可运行 | 约束 |
| 运行时依赖 | 只用 Python 标准库，不安装任何第三方包（具体用到哪些模块由代码计划决定） | 评测脚本不需要额外安装任何包；少依赖就少供应链风险，也避免与 U1 的依赖版本冲突 | NFR6.1 |
| HTTP 客户端 | 标准库的 `urllib.request`，每个请求带超时 | 只有四个同步请求，不需要连接池和重试；不自动重试正是 NFR2.3 的要求，标准库默认不重试。超时是套接字等待语义，不是请求总时限，这一限制已接受，见 `performance-requirements.md` 的 NFR7.2 | NFR7.2、NFR2.3 |
| 时间戳 | 固定偏移的东八区时区（`timezone(timedelta(hours=8))`），不使用 `zoneinfo` | Windows 上没有安装时区数据库时 `zoneinfo("Asia/Shanghai")` 不可用；北京时间没有夏令时，固定偏移足够 | NFR4.1 |
| 与 U1 的关系 | 不导入 U1 的任何模块，只通过 HTTP 交互 | ADR-005 | NFR3.2 |
| JSON Pointer | 自己实现取值（RFC 6901 的子集），边界固定如下，代码计划按此列测试用例：空字符串指向整个 `result`；其他路径必须以 `/` 开头，否则按路径不存在处理；`~1` 还原为 `/`，`~0` 还原为 `~`（先还原 `~1` 再还原 `~0`）；对象按键取值，键不存在为路径不存在；对数组，下标必须是 `0` 或不带前导零的十进制数字，`-`、带前导零（如 `01`）、负数、非数字、越界都按路径不存在处理；对标量（字符串、数字、布尔、null）继续往下取值按路径不存在处理；取到值为 `null` 是路径存在，其值为 null | 只有这一个小功能，不值得为它引入依赖；黄金数据集里只用到顶层键，但"路径缺失不能替代 null"（BR3.2）要求这些边界一致可测 | BR3.2 |
| 代码位置 | 仓库根目录下新建 `evaluator/` 目录，里面有自己的 `pyproject.toml`（无运行时依赖）、一个 Python 包和 `tests/` | 与 `backend/` 平级，物理上分开，U3 无法顺手导入 U1 的包 | NFR3.2 |
| 命令行入口 | `python -m` 加包名运行，参数见 `functional-spec.md`；`--timeout` 必须是正数 | 不安装脚本入口，减少环境差异 | NFR7.2 |
| 测试 | pytest（U1 已安装）加一个用标准库 `http.server` 在本机线程里起的假后端，按测试需要返回构造的响应、不响应或返回错误 | 评测的核对逻辑要用构造的响应验证通过与失败两种情况（`unit-of-work.md`）；假后端能验证请求顺序、请求正文和超时行为 | NFR3.1、NFR2.2、NFR2.3、NFR7.2 |
| 格式与静态检查 | Ruff（U1 已使用）；本地检查脚本扩展到覆盖 `evaluator/` | 与 U1 一致，不新增工具 | 团队约定 |
| 密钥扫描 | 沿用 U1 的三个模式，覆盖 `evaluator/` | 评测不使用任何凭证，扫描只是兜底 | NFR6.1 |

## 未选择的方案

- **requests 或 httpx**：多一个依赖，也自带重试或连接池等行为，不如标准库直接。
- **复用 U1 的 FastAPI TestClient 在进程内调用**：绕过 U1 的序列化和可信上下文，违反 ADR-005 备选 B 被否决的理由，也等于导入了 U1 代码。
- **把评测脚本放进 `backend/` 包里**：会让评测与被测对象共享依赖和模块路径，容易误导入 U1 代码。
- **用 pytest 直接当评测运行器**：评测要输出执行数、全通过数、失败字段和人工核对清单，不适合用测试报告承载；而且评测的运行对象是一个外部后端，不是单元测试。
