# 构建与测试总结：云端演示

依据：`construction/code-generation/`（计划、测试说明、代码摘要）、`construction/nfr-requirements/`、`construction/nfr-design/`、`construction/infrastructure-design/`、计划里的 Testing Contract。这个计划没有拆分单元。

## 总体状态

- 构建：通过（ruff、本机 CDK 合成）。
- 测试：全部通过。后端加网页 211、评测器 175、基础设施 42；没有失败、没有跳过。
- 第二次运行：部署第 5b 步登录后返回 500，回到 Code Generation 加了 ALB 安全组出站 443 规则（Step 11），本阶段对修改后的代码重跑了全部命令。
- 覆盖率：后端完整测试集 94.98%，`infra/` 的两个包 95% 和 97%，都高于 80% 的下限。
- 本机能验证的目标都已满足（`Met`）。剩下的是要在真实云环境里才能验证的目标（`Unverified`），由本计划后面的 Environment Provisioning（第 9 阶段）和 Deployment Execution（第 10 阶段）负责。按这一阶段的规则，只要还有 `Unverified` 的目标，本阶段就不算成功，需要你决定（见文末"结论"）。

## 测试类型清单

| 类型 | 文件 | 运行情况 |
|---|---|---|
| 单元测试 | 后端、评测器、`infra/` 的测试 | 已运行，全部通过 |
| 集成测试 | `integration-test-instructions.md` | 本机能测的部分已运行；云上部分归后续阶段 |
| 性能、安全测试说明 | 未生成 | Standard 策略不要求；性能与安全目标在下表里逐项列出 |

## 覆盖率预期

项目级下限 80% 行覆盖率（Testing Contract 的 infra 范围下限）。没有拆分单元，所以没有单元级目标。团队做法写的是"基础设施代码不设覆盖率下限"，这里按更严格的下限测量，结果也满足。

## Target Verification Matrix

| Target ID | Source | Expected | Actual | Evidence | Owning Stage | Verdict |
|---|---|---|---|---|---|---|
| TC-COV-80 | 计划 `## Testing Contract` scope_floor | 行覆盖率不低于 80% | 后端 94.98%；`infra/cs_demo/stack.py` 95%、`infra/scripts/wsl_docker.py` 97% | `test-results.md` 测试命令表第 3、4 条，退出码 0 | build-and-test | Met |
| TC-CI | 计划 `## Testing Contract` scope_floor | 合并前在 CI 里运行所选测试 | 不适用 | 计划里 CI Pipeline 还在后面（`aidlc-state.md` 的 `ci-pipeline` 为 EXECUTE 且未勾选）；注意团队做法写的是不建 CI，到那一阶段时需要你确认 | ci-pipeline | N/A（CI Pipeline, later in this plan, sets up CI to run these tests before merge） |
| TC-VOL | 计划 `## Testing Contract` strategy_volume | 每组件 5 到 8 个测试加关键边界集成测试 | FR12 7 个（含经 `/api/turn` 的集成测试）；容器文件、包装程序、堆栈三组合计 42 个 | `test-results.md`；`integration-test-instructions.md` | build-and-test | Met |
| TC-REG | 团队做法 Testing Posture | 原有后端与评测器测试保持通过 | 后端加网页 211（原 204 加新 7）全过；评测器 175 全过 | `test-results.md` 第 1、2 条 | build-and-test | Met |
| NFR1.4 | `nfr-requirements/security-requirements.md` | 公网只开 443，80 端口拒绝或跳转 | 无（端口由 Express Mode 管理，模板里不可见） | 需部署后扫描（`infra/README.md` 冒烟第 9 项） | deployment-execution | Unverified |
| NFR1.5 | 同上 | 容器只暴露应用端口，无调试或登录入口 | 模板：任务安全组只放行 ALB 安全组的 8000 端口；镜像只 `EXPOSE 8000`，非 root | `infra/tests/test_stack.py`、`test_container_files.py`；本机 `/healthz` 验证 | build-and-test | Met |
| NFR1.6 | 同上 | 仓库、镜像、模板、输出、日志无凭证 | 仓库密钥扫描通过；模板无 `AKIA`、无密码与客户端密钥输出；`.dockerignore` 排除 `.env`（含嵌套） | `backend/scripts/check.ps1`；`test_stack.py`；`test_container_files.py` | build-and-test（日志与真实堆栈输出的检查在 deployment-execution） | Met |
| NFR1.7 | 同上 | 任务角色只有两条 Bedrock 语句（配置文件与三区域基础模型，带条件），无 `*` | 模板断言通过：只在 `slice=bedrock` 有，恰好两条，整模板其他 IAM 资源无 `bedrock:` | `infra/tests/test_stack.py` | build-and-test | Met |
| NFR1.8 | 同上 | 超过 2000 字符的消息被拒绝 | 后端已有校验，原有测试通过 | `backend/tests`（原有测试） | build-and-test（云上冒烟第 6 项在 deployment-execution 再确认） | Met |
| NFR1.1-AUTH | `nfr-design/security-design.md` 1.1 | 公网每条路径都要先登录，正确密码登录后不出现 500 | 模板：认证规则先 Cognito 认证再转发，主机名去掉 `https://` 前缀；`auth`、`bedrock` 切片给 ALB 安全组加出站 TCP 443 规则（说明为 ASCII）。第一次部署 5b：未登录跳转到 Cognito 正常，登录后返回 500（缺出站规则） | `test_stack.py`；需重新部署后实测（5b、5c、5d，含 README 的出站规则只读检查） | environment-provisioning | Unverified |
| NFR2.1 | `scalability-requirements.md` | 只运行一个实例、一个工作进程 | 模板最小与最大任务数为 1；Dockerfile `--workers 1` | `test_stack.py`；`test_container_files.py` | build-and-test | Met |
| NFR2.2 | `reliability-requirements.md` | 停掉任务后 5 分钟内 `/healthz` 恢复 | 无 | 需部署后实测（冒烟第 8 项） | deployment-execution | Unverified |
| NFR2.3 | 同上 | 部署失败后一条删除命令清理干净 | 无 | 需在云上执行 `cdk destroy` 与残留查询 | environment-provisioning | Unverified |
| NFR3.2 | `performance-requirements.md` | 入口超时不小于 35 秒 | ALB 默认空闲超时 60 秒（设计决定，模板不设） | `infrastructure-specification.md`；需部署后确认 ALB 实际值 | deployment-execution | Unverified |
| NFR3.3 | 同上 | 部署 10 分钟内健康 | 无 | 需部署（5a） | environment-provisioning | Unverified |
| NFR3.4 | 同上 | 5 个并发演示回合全部 `completed` | 无 | 需部署（冒烟第 7 项） | deployment-execution | Unverified |
| NFR4.3 | `security-requirements.md` | 不建预算、告警、限流、自动下线 | 模板中没有预算、CloudWatch 告警、WAF、NAT 资源 | `test_stack.py` | build-and-test | Met |
| NFR4.5 | 同上 | 删除后按统一标签查不到残留（引导资源除外） | 模板中各资源都带 `Project=auto-cs-demo` | `test_stack.py`；需在云上执行删除并查询 | environment-provisioning | Unverified |
| NFR4.6 | `observability-requirements.md` | 标准输出日志进 3 天日志组，按 `trace_id` 可查 | 本机：回合记录写到标准输出（含经 `/api/turn` 的集成测试）；模板：日志组 3 天、删除即删 | `test_trace_stdout.py`；`test_stack.py`；需部署后在日志组里查（冒烟第 3 项） | deployment-execution | Unverified |
| NFR4.7 | 同上 | 日志不含消息、回复正文与凭证 | 本机：带标记文字的真实回合，标准输出不含标记；手机号与 VIN 经脱敏 | `test_trace_stdout.py` | build-and-test | Met |
| NFR5.1 | `reliability-requirements.md` | 从干净的已提交工作区部署 | `infra/README.md` 写明流程；真正执行在部署时 | 需部署时执行 | environment-provisioning | Unverified |
| NFR5.2 | 同上 | 镜像用精确锁定的依赖 | Dockerfile 按 `backend/pyproject.toml` 安装；基础镜像标签固定 | `test_container_files.py`；本机构建成功 | build-and-test | Met |
| FR5-MODE | `requirements.md` FR5、人定约束 | 云上只以 `APP_MODE=demo` 运行，测试接口不存在 | 模板里 `APP_MODE` 是常量 `demo`，上下文改不了 | `test_stack.py`；云上 `/api/test/*` 返回"未找到"需部署后确认 | build-and-test（云上确认在 deployment-execution） | Met |
| FR7-MODEL | `requirements.md` FR7 | 模型调用成功且 `result_code` 为 `OK` | 无 | 需部署后实测（5d、冒烟第 3 项，按 R-06 检查 `result_code`） | deployment-execution | Unverified |
| FR4.3 | `requirements.md` FR4.3 | 明文 HTTP 不返回业务内容 | 无 | Code Generation 标为 Deferred；需部署后检查（冒烟第 9 项） | deployment-execution | Unverified |

没有浏览器行为的目标是在 Node 或 DOM 模拟器里测的：这一工作没改网页。

## 就绪评估

| 项 | 结论 |
|---|---|
| 可构建 | 是 |
| 可测试 | 是，本机测试全部通过 |
| 可部署 | 代码和模板就绪；云上行为还没有任何验证，12 个目标要等部署后才能判定 |

## 已知限制

- 第一次部署的 5a 已经验证了风险 4（CDK 经 WSL Docker 的登录与推送）和任务在公有子网能拉到镜像，`/healthz` 返回 `ok`。已知风险 1（认证规则挂在 Express Mode 管理的监听器上）要在 5c 验证。
- ALB 出站 443 规则挂在 Express Mode 管理的安全组上，服务更新时可能被收回；README 在 5b、5c、5d 之后各做一次只读检查，规则丢失就停下回来问。
- 计划里后面还有 CI Pipeline 阶段，而团队做法写的是不建 CI，到那一阶段需要你决定。
- 云端部署由 Environment Provisioning 负责；Deployment Execution 做冒烟检查。

## 结论

本机能做的全部通过。按这一阶段的规则，还有 12 个 `Unverified` 目标，本阶段判为未通过。它们全部需要真实部署，代码里没有可以修的东西，所以没有"带修复重试"的选项。是接受并继续，还是停在这里，由你决定。
