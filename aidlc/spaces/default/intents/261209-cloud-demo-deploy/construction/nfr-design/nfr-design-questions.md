# NFR 设计：问题

依据：`construction/nfr-requirements/` 的六份文档（已批准）。大部分设计是从需求直接推出来的，我已经起草了文档，但还有两处设计选择会改变结果，需要你来定。

我先起草的文档放在同一个文件夹里（`logical-components.md`、`performance-design.md`、`security-design.md`、`scalability-design.md`、`reliability-design.md`、`observability-design.md`）。你回答之后，我按你的答案重新保存它们，再请你确认。

## Q1 要不要给页面加一道访问口令

现在的设计是：公网上任何人打开地址就能选身份、开始对话（这是你定的"模拟登录"）。要不要在入口加一道最简单的门，比如一个所有人共用的访问口令，只发给你要演示的人？它不能防住知道口令的人刷接口，但能挡住偶然碰到地址的陌生人和扫描程序。需求分析时你选了"不加限流"，这一条是另一回事：它不限制次数，只限制谁能进来。

A. 不加。保持你定的：任何人打开地址就能用
B. 加一个共用口令。具体放在哪一层、怎么发给别人，由基础设施设计决定；后端代码不改（约束 C7）
X. Other (please specify)

[Answer]: B. 加共用的用户名和密码（原话：放个用户名密码）

## Q2 容器规格选哪一档

规格决定每小时的固定费用，也决定被刷时进程内存能撑多久。后端不做本地推理，计算量很小。

A. 能满足 5 个并发回合的最小规格（最省钱，内存少，被刷时更快被杀并重启）
B. 比最小规格大一档（贵一点，内存多一些，被刷时撑得久一点）
X. Other (please specify)

[Answer]: A

## Consolidated Summary Confirmation

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
