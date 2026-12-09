# 已发现的规则

只记录负责人明确说过的硬性约束。做法类的决定留在 `team-practices.md` 里。

## Mandated

- ALWAYS 公网部署只使用演示模式（`APP_MODE=demo`，模拟登录、合成数据）。
- ALWAYS 把运行角色的 Bedrock 权限限制在 us-east-1 的单个模型 `us.amazon.nova-pro-v1:0`。

## Forbidden

- NEVER 在公网部署生产模式（没有登录的 `APP_MODE=production`）。
- NEVER 给运行角色授予 `us.amazon.nova-pro-v1:0` 之外的 Bedrock 模型权限。
