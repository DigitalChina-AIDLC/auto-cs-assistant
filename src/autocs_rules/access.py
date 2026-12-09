"""身份与权限判定（AccessPolicy）。

实现：BR2.1（身份只来自已登记的登录身份，未知即拒绝）、BR2.2（车主只能访问本人、同租户车辆）、
BR2.3（跨租户和不存在的车辆统一 NOT_ACCESSIBLE）、BR2.4（按角色判定操作，坐席预约为
ROLE_DENIED）；NFR4.1 至 NFR4.3。
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from autocs_rules.models import AccessDecision, ActorContext, Role

_ALLOWED = AccessDecision(allowed=True)
_NOT_ACCESSIBLE = AccessDecision(allowed=False, reason="NOT_ACCESSIBLE")
_ROLE_DENIED = AccessDecision(allowed=False, reason="ROLE_DENIED")

# BR2.4：受角色控制的操作。预约本次不实现，owner 和 advisor 的预约由 U4 按服务边界处理。
CONTROLLED_OPERATIONS: frozenset[str] = frozenset(
    {"vehicle_query", "telemetry_query", "handoff", "roadside", "appointment"}
)
_ROLE_OPERATIONS: Mapping[Role, frozenset[str]] = {
    "owner": frozenset({"vehicle_query", "telemetry_query", "handoff", "roadside", "appointment"}),
    "agent": frozenset({"vehicle_query", "telemetry_query", "handoff", "roadside"}),
    "advisor": frozenset({"vehicle_query", "appointment"}),
}


class UnknownActorError(PermissionError):
    """actor_id 不在已登记身份中，请求被拒绝（BR2.1）。"""


def build_actor_context(actor_id: str, registry: Iterable[Mapping[str, object]]) -> ActorContext:
    """按登录身份 actor_id 在 registry（U2 夹具中的 actors 列表）里生成 ActorContext。

    tenant 和 role 只取自 registry，不接受请求体或模型输出中的同名字段。
    """
    for record in registry:
        if record.get("id") == actor_id:
            role = record.get("role")
            return ActorContext.model_validate(
                {
                    "actor_id": actor_id,
                    "tenant": record.get("tenant"),
                    "role": role,
                    "owner_id": actor_id if role == "owner" else None,
                }
            )
    raise UnknownActorError(f"未登记的身份：{actor_id}")


def check_vehicle_access(
    actor: ActorContext, vehicle: Mapping[str, object] | None
) -> AccessDecision:
    """判定 actor 能否访问 vehicle；vehicle 为 None 表示车辆不存在。

    他人车辆、跨租户车辆和不存在的车辆返回同一个 NOT_ACCESSIBLE 结果。
    """
    if vehicle is None or vehicle.get("tenant") != actor.tenant:
        return _NOT_ACCESSIBLE
    if actor.role == "owner" and vehicle.get("owner_id") != actor.actor_id:
        return _NOT_ACCESSIBLE
    return _ALLOWED


def check_operation(actor: ActorContext, intent: str) -> AccessDecision:
    """按角色判定 intent 是否可执行；不属于 CONTROLLED_OPERATIONS 的意图不受角色限制。"""
    if intent not in CONTROLLED_OPERATIONS:
        return _ALLOWED
    if intent in _ROLE_OPERATIONS[actor.role]:
        return _ALLOWED
    return _ROLE_DENIED
