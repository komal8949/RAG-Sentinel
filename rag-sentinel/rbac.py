"""
RBAC / ABAC access-control engine.

Core security principle for this RAG system:
    Access is enforced at the RETRIEVAL layer, before any content reaches
    the LLM. Unauthorized chunks are never placed in the model's context,
    so no prompt injection or jailbreak inside a document can leak them.

Access decision combines three independent gates (all must pass):
    1. Clearance:  user.clearance_level >= chunk.classification
    2. Department: chunk.department in user's allowed departments (or shared)
    3. Source:     chunk.source_type in user's allowed source types
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Iterable
import json
import os


class Classification(IntEnum):
    PUBLIC = 0
    INTERNAL = 1
    CONFIDENTIAL = 2
    RESTRICTED = 3

    @classmethod
    def parse(cls, value) -> "Classification":
        if isinstance(value, Classification):
            return value
        if isinstance(value, int):
            return cls(value)
        return cls[str(value).strip().upper()]


# A department value that is readable by everyone regardless of dept membership.
SHARED_DEPARTMENT = "SHARED"


@dataclass(frozen=True)
class Role:
    name: str
    max_clearance: Classification
    allowed_departments: frozenset[str]
    allowed_source_types: frozenset[str]


@dataclass(frozen=True)
class User:
    user_id: str
    name: str
    department: str
    roles: tuple[str, ...]


@dataclass
class AccessDecision:
    allowed: bool
    reasons: list[str] = field(default_factory=list)


class AccessControlEngine:
    """Resolves effective permissions for a user and authorizes chunk access."""

    def __init__(self, roles: dict[str, Role], users: dict[str, User]):
        self.roles = roles
        self.users = users

    # ---- effective (union of all of a user's roles) permissions ----
    def effective_clearance(self, user: User) -> Classification:
        return max(
            (self.roles[r].max_clearance for r in user.roles if r in self.roles),
            default=Classification.PUBLIC,
        )

    def effective_departments(self, user: User) -> set[str]:
        depts: set[str] = {user.department, SHARED_DEPARTMENT}
        for r in user.roles:
            if r in self.roles:
                depts |= set(self.roles[r].allowed_departments)
        return depts

    def effective_source_types(self, user: User) -> set[str]:
        srcs: set[str] = set()
        for r in user.roles:
            if r in self.roles:
                srcs |= set(self.roles[r].allowed_source_types)
        return srcs

    # ---- the authorization gate ----
    def authorize(self, user: User, meta: dict) -> AccessDecision:
        reasons: list[str] = []
        ok = True

        chunk_class = Classification.parse(meta.get("classification", "PUBLIC"))
        if self.effective_clearance(user) < chunk_class:
            ok = False
            reasons.append(
                f"clearance {self.effective_clearance(user).name} "
                f"< required {chunk_class.name}"
            )

        dept = meta.get("department", SHARED_DEPARTMENT)
        if dept not in self.effective_departments(user):
            ok = False
            reasons.append(f"department '{dept}' not in user scope")

        src = meta.get("source_type", "")
        if src not in self.effective_source_types(user):
            ok = False
            reasons.append(f"source_type '{src}' not permitted")

        if ok:
            reasons.append("authorized")
        return AccessDecision(allowed=ok, reasons=reasons)

    def filter_chunks(self, user: User, chunks: Iterable[dict]) -> tuple[list[dict], int]:
        """Return (allowed_chunks, denied_count) for auditability."""
        allowed, denied = [], 0
        for c in chunks:
            if self.authorize(user, c.get("metadata", c)).allowed:
                allowed.append(c)
            else:
                denied += 1
        return allowed, denied


# ----------------------- loading from policy files -----------------------
def load_engine(policy_dir: str) -> AccessControlEngine:
    with open(os.path.join(policy_dir, "access_policies.json")) as f:
        policy = json.load(f)
    with open(os.path.join(policy_dir, "users.json")) as f:
        users_raw = json.load(f)

    roles = {
        name: Role(
            name=name,
            max_clearance=Classification.parse(r["max_clearance"]),
            allowed_departments=frozenset(r["allowed_departments"]),
            allowed_source_types=frozenset(r["allowed_source_types"]),
        )
        for name, r in policy["roles"].items()
    }
    users = {
        u["user_id"]: User(
            user_id=u["user_id"],
            name=u["name"],
            department=u["department"],
            roles=tuple(u["roles"]),
        )
        for u in users_raw
    }
    return AccessControlEngine(roles, users)
