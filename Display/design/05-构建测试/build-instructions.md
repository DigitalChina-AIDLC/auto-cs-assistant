# 构建说明

依据：各单元的 `construction/<unit>/code-generation/code-summary.md` 和 `unit-test-instructions.md`（U1 至 U6）。

## 环境

| 项目 | 要求 |
|---|---|
| Python | 3.12 |
| Node | 18 或更高版本（本机 v26），只用于演示页的逻辑测试 |
| 操作系统 | Windows、macOS、Linux 均可；以下命令在仓库根目录执行 |
| AWS 凭证 | 离线构建和测试不需要；只有评测器在线模式和部署需要 |

## 安装依赖

```bash
python -m pip install -e ".[dev]"
```

可选依赖 `aws`（boto3、redis）只在部署模式需要：`python -m pip install -e ".[dev,aws]"`。

## 构建与静态检查

本项目是 Python 包，没有编译步骤。构建验证就是安装成功加静态检查：

```bash
python -m ruff check src tests
python -m ruff format --check src tests
python -m mypy src
```

## 运行

| 目的 | 命令 |
|---|---|
| 全量单元测试 | `python -m pytest -q` |
| 演示页逻辑测试 | `node --test tests/u6_demo_web/js/` |
| 离线评测核心 20 例 | `python -m autocs_evaluator --dataset <黄金数据集.json> --mode offline --repeat 3 --out eval-out/<名称>` |
| 本地演示页 | `python -m autocs_conversation.local_app --static web/demo --stub-model`，浏览器打开 `http://127.0.0.1:8000/` |

## 镜像

U2 和 U4 各有 `deploy/<unit>/Dockerfile`（arm64）。U4 的镜像需要流水线先生成 `deploy/u4-conversation/inference.json`。镜像构建和推送在部署流水线阶段处理，本阶段不构建镜像。

## 基础设施代码

CDK 栈（CoreStack、ToolsStack、KnowledgeStack、ConversationStack）尚未编写，属于部署流水线阶段。本阶段没有 IaC 可做 `cdk synth`。

## 常见问题

- `pip install` 报 `mcp` 版本冲突：`mcp` 锁定在 `<2`，因为 2.x 去掉了 FastMCP。
- `node --test` 找不到：本机没有 Node 时，`tests/u6_demo_web/test_js.py` 会跳过并输出“页面逻辑未验证”。
- 评测器退出码 2：数据集路径不对、夹具或规则与数据集声明不一致，或写后扫描发现未脱敏内容。
