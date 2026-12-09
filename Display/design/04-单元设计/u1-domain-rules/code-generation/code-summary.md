# 代码摘要：U1 u1-domain-rules

依据：`code-generation-plan.md`（已批准）、`unit-test-instructions.md`、`construction/u1-domain-rules/functional-design/`、`construction/u1-domain-rules/nfr-requirements/`。Testing Contract：`sha256:84a5a3e61887c7d1c1b47e52b3e4f07013bf47372f8d52d0a6cb13a845efc046`（test-after，Minimal）。

## 新建的文件

| 文件 | 内容 |
|---|---|
| `pyproject.toml` | 项目 `autocs`。依赖 pydantic，开发依赖 pytest、ruff、mypy；包含 ruff（行宽 100）、mypy strict（启用 pydantic 插件）和 pytest 配置 |
| `src/autocs_rules/__init__.py` | 公共接口导出 |
| `src/autocs_rules/py.typed` | 类型标记 |
| `src/autocs_rules/models.py` | entities.md 中的全部实体（frozen）；SafetyVerdict 和 TriageAssessment 都带规则版本和词典版本 |
| `src/autocs_rules/loader.py` | `load_rules`、`load_lexicon`、`RulesLoadError`（BR1.1） |
| `src/autocs_rules/access.py` | BR2.1 至 BR2.4 |
| `src/autocs_rules/privacy.py` | BR3.1 至 BR3.4 |
| `src/autocs_rules/safety.py` | BR4.1 至 BR4.5 |
| `src/autocs_rules/triage.py` | BR5.1 至 BR5.8 |
| `src/autocs_rules/routes.py` | BR6.1、BR6.2，共 18 类路由 |
| `src/autocs_rules/data/business_rules.json` | 与资料中 `业务规则.json` 逐字节相同（2123 字节） |
| `src/autocs_rules/data/redline_lexicon.json` | 红线词典 RL-LEX-V1，7 个 RED 症状码都有单词条目和组合条目 |
| `tests/u1_domain_rules/`（9 个文件） | `conftest.py` 和 7 个测试文件，共 68 个测试 |
| `src/autocs.egg-info/` | 执行 `pip install -e` 时自动生成 |

## 关键实现决定

- **北京时间用固定的 UTC+8 偏移，没有用 zoneinfo。** 原因是 Windows 上的 Python 没有时区数据库，计划里也没有列入 tzdata 包。北京自 1991 年起不再实行夏令时，所以两种做法算出的时间相同。
- **接口补充**：
  - `load_lexicon` 增加了可选参数 `rules`，用来校验词典是否覆盖了全部 RED 症状码。
  - `triage` 增加了可选参数 `lexicon_version`。
  - 车辆数据和身份清单都用 `业务样本.json` 原有结构的字典表示，没有新增数据模型。
- **存疑时一律从严**：
  - 红色灯但图标查不到对应条目时，判为 RED，症状码记为 OTHER。
  - 位置脱敏时，地址里“自治区”的“区”字不作为截断点。
  - 索要手机号或联系方式的句子，只有带“发”“给我”这类请求动词才算隐私请求；完整 VIN 只要提到就算隐私请求。
- **历史快照只用于披露**：历史快照不参与定级，包括其中的红色灯。这样做与计划一致。

## 测试结果

在仓库根目录用 Python 3.12.10 运行：

| 命令 | 结果 |
|---|---|
| `python -m pytest tests/u1_domain_rules -q` | 68 passed。红线测试集 25 条全部命中，召回率 100% |
| `python -m ruff check src/autocs_rules tests/u1_domain_rules` | All checks passed |
| `python -m ruff format --check src/autocs_rules tests/u1_domain_rules` | 17 files already formatted |
| `python -m mypy src/autocs_rules` | Success: no issues found in 8 source files |

## Loop-back 1 修复（构建与测试阶段发现）

- **问题**：SMOKE_FIRE 的词条“着火”按子串匹配，“打不着火”“我的车打不着火了”被误判为红线（离线评测 CORE-01、CORE-08）。
- **修改**：
  - `models.py`：`LexiconEntry` 增加可选字段 `exclude_terms`。
  - `safety.py`：匹配前先把排除短语替换为分隔符，再匹配单词条目和组合条目。
  - `redline_lexicon.json`：词典升为 RL-LEX-V2。SMOKE_FIRE 的排除短语只保留否定式“打不着火”“点不着火”“不着火”；同时补充单词条目“烧焦”“冒白烟”“冒黑烟”“冒青烟”。
- **评审后的收窄**：第一版还排除了“打着火”“点着火”“着车”等，代码评审（advisory，NOT-READY）用实例证明会漏判真实起火，例如“车被点着火了”“看着车头一直冒白烟”。已按评审意见删去这些短语。
- **测试**：新增 3 条“打不着火”类不命中的回归、14 条真实起火仍命中的保留测试（含评审列出的漏判句），以及一条结构性测试：每个排除短语都必须是含起火词的否定式。全量 `python -m pytest -q` 为 375 passed，ruff 和 mypy 通过。
- **遗留**：词典升版后需要售后与法务重新签字；`entities.md` 和 BR4.2 尚未写入 `exclude_terms` 的定义。

## 写了但这一阶段没有运行的测试

没有。本单元的全部测试都已运行。

## 与计划的差异和遗留问题

- **CORE-12 用了同义句**：计划和黄金数据集说明中都没有 CORE-12 的原句，测试里用的是意思相同的句子。CORE-04、CORE-05、CORE-06 用的是功能规格 WF2 里的示例片段。这几条需要在 Build and Test 阶段用黄金数据集核对。
- **确认令牌的格式未定义**：资料里没有定义确认令牌的格式。目前只处理“令牌”或“token”字样后面的内容。
- **历史快照中的红色灯不会触发红线**：这样做符合计划，但不是最保守的选择，需要人工确认。
- **构建缓存没有被 git 忽略**：`src/autocs.egg-info/`、`.pytest_cache`、`.mypy_cache`、`.ruff_cache` 不在 `.gitignore` 里。`.gitignore` 是你的文件，所以没有改动。
- **红线词典需要签字**：发布前需要售后与法务签字。
