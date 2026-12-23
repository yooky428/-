from enum import StrEnum
from typing import Any


class RoleCode(StrEnum):
    USER = "user"
    KB_ADMIN = "kb_admin"
    AGENT = "agent"
    GLOBAL_ADMIN = "global_admin"


ALL_ROLES = frozenset(role.value for role in RoleCode)


def derive_capabilities(roles: set[str] | frozenset[str]) -> dict[str, bool]:
    """按《API 接口设计》4.3 的角色矩阵派生能力。

    知识库级管理仍需结合成员关系，在领域服务中二次判断。
    """
    is_global_admin = RoleCode.GLOBAL_ADMIN in roles
    is_kb_admin = RoleCode.KB_ADMIN in roles
    is_agent = RoleCode.AGENT in roles

    return {
        "account_manage": is_global_admin,
        "kb_create": is_kb_admin or is_global_admin,
        "kb_manage_all": is_global_admin,
        "ticket_read_all": is_kb_admin or is_agent or is_global_admin,
        # 全局管理员对工单处理只读，即使同时拥有客服角色。
        "ticket_reply": is_agent and not is_global_admin,
        "ticket_close": is_agent and not is_global_admin,
        "feedback_read_all": is_agent or is_global_admin,
        "feedback_read_managed_kb": is_kb_admin,
        "history_read_all": is_global_admin,
    }


def as_capability_payload(roles: set[str] | frozenset[str]) -> dict[str, Any]:
    return derive_capabilities(roles)
