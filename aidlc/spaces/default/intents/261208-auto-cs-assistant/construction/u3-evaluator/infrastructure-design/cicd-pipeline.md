# 构建与检查流程：u3-evaluator

依据：`construction/u3-evaluator/nfr-requirements/tech-stack-decisions.md`（只用标准库、Ruff、pytest 加本机假后端、`evaluator/` 目录）、`security-requirements.md`（NFR3.1、NFR3.2、NFR3.4、NFR6.1）、`reliability-requirements.md`、U1 已有的本地检查脚本与不搭 CI 服务的决定（见 `construction/u1-cs-backend/infrastructure-design/cicd-pipeline.md`）。本阶段没有向你提问。

U3 没有构建、打包或部署步骤：`evaluator/` 里的 Python 源码改完就是交付物，开发者从仓库运行。

## 本地检查脚本

在 `evaluator/scripts/` 下提供自己的检查脚本（Windows 用 PowerShell 版本 `check.ps1`，其他系统用 shell 版本 `check.sh`，步骤相同），在仓库根目录运行。它与 U1 的 `backend/scripts/check.*` 互相独立：不改 U1 的脚本，U1 的脚本也不检查 `evaluator/`。任一步失败即停止并返回非零退出码。

| 顺序 | 步骤 | 内容 | 失败条件 |
|---|---|---|---|
| 1 | 格式与静态检查 | 对 `evaluator` 目录运行 `ruff format --check` 与 `ruff check` | 任何格式差异或 lint 错误 |
| 2 | 单元与接口测试 | pytest 运行 `evaluator/tests`：用构造的响应验证核对规则通过与失败两种情况（BR3.1 至 BR3.5、BR4.1、BR5.1 至 BR5.4、BR6.x、BR7.x）、JSON Pointer 边界、百分位算法、重复运行的不稳定标记；用本机线程里的假后端验证请求顺序、请求路径、请求头、请求正文、超时、不重试、退出码（NFR2.2 至 NFR2.5、NFR3.1、NFR7.2） | 任一测试失败 |
| 3 | 静态检查 | pytest 里的一组测试读取 `evaluator/` 下的 Python 源码，核对：没有导入 `cs_backend`，没有 `/api/demo` 字符串（NFR3.2）；没有 AWS 访问密钥 ID 模式、`aws_secret_access_key` 字样、凭证文件路径拼接（NFR6.1；匹配关键字用拼接构造，避免测试文件匹配到自己）；没有读取 `~/.aws` 的写法（NFR6.1） | 任一匹配 |

检查脚本不运行评测本身，不访问真实后端，不调用 Bedrock，也不需要 AWS 凭证。U1 的密钥扫描脚本只扫 `backend/`，所以 `evaluator/` 的密钥检查由上表步骤 3 负责，不修改 U1 的脚本。

## 运行评测（手动步骤）

| 步骤 | 何时运行 | 内容 |
|---|---|---|
| 启动后端 | 评测之前 | 按 U1 的启动脚本，以 `APP_MODE=test` 启动 U1 |
| 运行评测 | 第二天基线、修复后复测 | 在仓库根目录用 `evaluator/scripts/run.ps1` 或 `run.sh` 启动（脚本负责把 `evaluator` 放进 Python 的模块搜索路径，并把参数原样交给评测），例如加 `--output evaluator/results/baseline.json`；需要核对延迟目标时加 `--repeat`，次数按 `performance-requirements.md` 的 NFR7.7 算 |
| 记录 | 每次运行之后 | 按资料包"成绩记录"表手填基线实测、根因、复测；同版本复测使用同一数据版本和推理配置（NFR7.15） |

## 交付与回滚

- 交付方式：随仓库提交，开发者从仓库运行。
- 回滚：回到上一个通过检查的 git 提交。没有数据迁移，也没有要清理的缓存；`evaluator/results/` 里的结果文件被 `evaluator/.gitignore` 忽略，不随提交。

## 密钥与配置

- U3 没有任何密钥：不使用 AWS 凭证。配置只有 U1 的地址（`--base-url` 或环境变量 `CS_BASE_URL`），不含敏感值；带账号口令的地址会被拒绝（NFR6.1）。
- 仓库提供的 `evaluator/` 里不放 `.env` 之类的配置文件。

## 以后接入 CI

第二天之后如需 CI，把上表步骤 1 至 3 原样放进 CI 即可，不需要 AWS 凭证；对真实后端运行评测不放进 CI（需要真实模型调用和测试模式后端）。
