# 需求分析：问题

起始请求：把已完成的汽车行业智能客服系统（v0.1.0，本机交付）部署到 AWS 云上做公网演示：只开演示模式（模拟登录，数据为合成数据），运行角色按最小权限只允许调用 Bedrock 的 `us.amazon.nova-pro-v1:0`，不设预算上限。

已经定下、这里不再问的事（来自你的话和团队做法）：AWS CDK（Python）、本机命令部署、一个演示环境、只开 demo 模式、运行角色只能调用一个模型、先做最小端到端切片（容器通过 `/healthz`）、基础设施代码不做静态检查、版本用 git 标签标记并推送。

下面只问我不可能知道的、和你的实际情况有关的事。

## Q1 公网地址与加密

演示给别人看时，访问地址要什么形式？

A. AWS 自动分配的地址即可，只要是 HTTPS（浏览器不报不安全）
B. AWS 自动分配的地址即可，HTTP 也可以接受
C. 要用自己的域名（你已经有域名，并能在 DNS 里加记录）
X. Other (please specify)

[Answer]:A

## Q2 演示放多久

这个云上环境准备开多久？

A. 只开几天，演示完就整体删除（所有云资源一次删净）
B. 开几周，期间保持在线，之后再决定是否删除
C. 长期保留
X. Other (please specify)

[Answer]:A

## Q3 防止被刷

你说不设预算上限。公网上没有任何限制时，别人反复发请求，每个回合都会调用 Bedrock 并产生费用。要不要至少加一层限流？

A. 不加，按"没有任何限制"处理（费用风险由你承担，已接受）
B. 在应用里加一个简单的请求频率限制（例如每个来源地址每分钟若干次），超过就返回"请求过多"
C. 在 AWS 入口处用托管的限流规则拦截（AWS WAF 的请求频率规则）
X. Other (please specify)

[Answer]:A

## Q4 模型默认值

仓库里 `BEDROCK_MODEL_ID` 的默认值仍是在这个账号里不可用的 Claude 3.5 Haiku，要靠环境变量改成 Nova Pro。

A. 只在部署配置里设置 `BEDROCK_MODEL_ID`，不改后端代码
B. 部署配置里设置，同时把后端的默认值改成 Nova Pro（要改后端代码并重跑检查脚本）
X. Other (please specify)

[Answer]:A

## Q5 已知的回复问题（BUG-001）

上一项工作发现的问题还没修：回复里的风险等级措辞可能和规则结果不一致（例如规则结果没有风险等级，回复却写"风险等级为红色，建议暂停行驶"）。上云后任何人都能看到它。

A. 带着这个问题部署，页面上不特别说明（演示数据是合成的）
B. 带着这个问题部署，并在页面上提示"这是演示系统，回复仅供演示，不代表真实建议"
C. 先修这个问题再部署（本工作里会多出后端代码修改和重跑检查的步骤）
X. Other (please specify)

[Answer]:A

## Q6 云上"通过"的标准

部署完怎样算成功？黄金数据集评测需要测试模式的控制接口，不能在公网的演示模式下跑。

A. 云上只做冒烟检查：`/healthz` 返回正常，页面能打开并列出 5 个身份，演示模式发一句话得到回复；黄金数据集仍在本机对同一个标签的代码跑
B. 除了 A，还要在云上另起一个只有你能访问的测试模式实例来跑黄金数据集
X. Other (please specify)

[Answer]:A

## Consolidated Summary Confirmation

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
