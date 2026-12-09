# 构建说明：汽车行业智能客服系统（u1、u2、u3）

依据：三个单元各自的 `code-generation/unit-test-instructions.md` 与 `code-summary.md`、`infrastructure-design/cicd-pipeline.md`、`nfr-requirements/tech-stack-decisions.md`。

整个项目是 Python 3.11 以上的代码加一组静态网页，没有编译、打包或部署步骤：改完源码就是交付物，开发者从仓库运行。构建的含义是：装好依赖、通过格式与静态检查、通过全部测试。

## 依赖安装

| 项目 | 命令（在仓库根目录） | 说明 |
|---|---|---|
| U1 后端和开发工具 | `python -m pip install -e "backend[dev]"` | 安装 fastapi、starlette、uvicorn、pydantic、boto3 和开发依赖 pytest、httpx、ruff，版本在 `backend/pyproject.toml` 里用 `==` 锁定 |
| U2 网页界面 | 无 | 静态 HTML、JavaScript、CSS，没有构建工具链，没有依赖 |
| U3 评测脚本 | 无 | 只用标准库；测试沿用 U1 已装的 pytest 与 ruff |

本次构建环境已经装好这些依赖，没有重新安装。

## 环境设置

| 变量 | 用途 | 默认值 | 说明 |
|---|---|---|---|
| `APP_MODE` | 后端模式：`production`、`demo`、`test` | `production` | 启动脚本的 `-Mode` 参数会设置它；评测需要 `test` |
| `PORT` | 后端端口 | 8000 | 启动脚本的 `-Port` 参数 |
| `AWS_REGION` | Bedrock 区域 | `us-east-1` | 凭证交给 boto3 默认凭证链（环境变量或本机 AWS 配置），仓库里没有任何密钥 |
| `BEDROCK_MODEL_ID` | 模型标识 | `anthropic.claude-3-5-haiku-20241022-v1:0` | **注意：这个默认值在当前账号不可用**，见下面"模型"一节 |
| `CS_BASE_URL` | U3 评测脚本访问的后端地址 | `http://127.0.0.1:8000` | 命令行 `--base-url` 优先 |

### 模型

默认的 Claude 3.5 Haiku 在当前账号的 us-east-1 里已经找不到（`ResourceNotFoundException`）。换成 Claude Haiku 4.5 后，Bedrock 返回"不允许从不受支持的国家或地区访问 Anthropic 模型"，所以这个账号目前不能调用 Anthropic 的模型。本次构建与测试按你的选择改用 Amazon Nova Pro：运行后端和冒烟脚本前设置

```
$env:BEDROCK_MODEL_ID = "us.amazon.nova-pro-v1:0"
```

仓库里的默认值没有改。之后换回 Claude 或别的模型，只改这个环境变量，代码不用动；换模型后要重新跑冒烟脚本和评测。

## 构建命令与验证

没有编译步骤。构建验证就是下面的检查脚本，两个脚本互相独立，任一步失败即返回非零退出码：

| 命令（在仓库根目录，PowerShell） | 内容 |
|---|---|
| `pwsh -NoProfile -File backend/scripts/check.ps1` | U1 与 U2：`ruff format --check backend`、`ruff check backend`、`python backend/scripts/secret_scan.py`、`python -m pytest backend/tests -q`（U2 的静态检查与托管测试在 `backend/tests/test_web_ui.py` 里） |
| `pwsh -NoProfile -File evaluator/scripts/check.ps1` | U3：`ruff format --check evaluator`、`ruff check evaluator`、`python -m pytest evaluator/tests -q` |

其他系统用同目录的 `check.sh`，步骤相同。

## 对真实后端运行评测（需要 AWS 凭证和可用的模型）

1. 设置模型：`$env:BEDROCK_MODEL_ID = "us.amazon.nova-pro-v1:0"`（或其他可用模型）。
2. Bedrock 冒烟：`python backend/scripts/bedrock_smoke.py`，通过才继续。
3. 终端一，以测试模式启动后端：`pwsh backend/scripts/run.ps1 -Mode test`。
4. 终端二，运行评测：`pwsh evaluator/scripts/run.ps1 --output evaluator/results/baseline.json`。
5. 需要核对延迟目标时，先 `--repeat 1` 跑一次，读出延迟统计里"调用了模型的回合"的样本数 m，再用 `--repeat` 为 ceil(40 / m)（至少 3）重跑；本次 m 为 16，用了 3 次。
6. 退出码：0 全部通过，1 有用例没通过，2 数据集、后端或参数不可用。

## 网页界面的人工验证

按 `construction/u2-web-chat-ui/code-generation/unit-test-instructions.md` 的人工验证清单，在浏览器里核对。以演示模式或测试模式启动后端后打开 `http://127.0.0.1:8000/`。

## 常见问题

| 现象 | 原因与处理 |
|---|---|
| 冒烟脚本 `ResourceNotFoundException` | 模型在该区域不可用；换一个可用的模型标识 |
| 冒烟脚本 `ValidationException`，信息提到不受支持的国家或地区 | Anthropic 模型对当前账号所在位置不开放；改用 Amazon Nova 等其他模型，不要尝试绕开 |
| 评测退出码 2，提示后端未以测试模式启动 | 用 `-Mode test` 启动后端 |
| 评测对非本机地址运行 | 输出开头会警告：测试重置会清空该后端的会话与工单 |
| 页面显示"演示登录未开启" | 后端不是演示或测试模式；用 `-Mode demo` 或 `-Mode test` 启动 |
| 在 Windows 上连接被拒绝的评测约 2 秒才返回 | Windows 对被拒绝的连接有重试等待，属正常现象 |
