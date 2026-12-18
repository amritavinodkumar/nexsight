"""Identity -> institutional role resolution.

Sources, in order of precedence (all are combined):
  1. Entra ID app roles   (token `roles` claim; values configured in the app registration manifest)
  2. Entra ID security groups mapped by an administrator (GroupRoleMapping)
  3. Administrator assignments made in NexSight (UserRole.source == "admin"), which persist across sign-ins
Entra-derived roles/scopes are re-evaluated on every sign-in so revocations in Entra take effect.
"""
from sqlalchemy import select, delete
from sqlalchemy.orm import Session
from ..core import models as m

ENTRA_SOURCES = ("entra_app_role", "entra_group", "demo")


def resolve_identity(db: Session, user: m.User, app_roles: list[str], group_ids: list[str],
                     source_tag: str = "entra") -> dict:
    report = {"app_roles_matched": [], "groups_matched": [], "admin_roles": [], "unmatched_app_roles": []}
    role_src_app = "demo" if source_tag == "demo" else "entra_app_role"
    role_src_grp = "demo" if source_tag == "demo" else "entra_group"

    # Drop previously Entra-derived assignments; they are rebuilt from current claims.
    db.execute(delete(m.UserRole).where(m.UserRole.user_id == user.id, m.UserRole.source.in_(ENTRA_SOURCES)))
    db.execute(delete(m.UserDepartmentScope).where(m.UserDepartmentScope.user_id == user.id,
                                                   m.UserDepartmentScope.source.in_(ENTRA_SOURCES)))
    db.execute(delete(m.UserDivisionScope).where(m.UserDivisionScope.user_id == user.id,
                                                 m.UserDivisionScope.source.in_(ENTRA_SOURCES)))
    db.flush()
    existing = {ur.role_id for ur in db.scalars(select(m.UserRole).where(m.UserRole.user_id == user.id))}
    report["admin_roles"] = [db.get(m.Role, rid).key for rid in existing]

    for value in app_roles:
        role = db.scalar(select(m.Role).where(m.Role.entra_app_role == value))
        if not role:
            report["unmatched_app_roles"].append(value)
            continue
        if role.id not in existing:
            db.add(m.UserRole(user_id=user.id, role_id=role.id, source=role_src_app))
            existing.add(role.id)
        report["app_roles_matched"].append({"value": value, "role": role.key})

    if group_ids:
        maps = db.scalars(select(m.GroupRoleMapping).where(m.GroupRoleMapping.entra_group_id.in_(group_ids))).all()
        seen_d, seen_v = set(), set()
        for gm in maps:
            if gm.role_id not in existing:
                db.add(m.UserRole(user_id=user.id, role_id=gm.role_id, source=role_src_grp))
                existing.add(gm.role_id)
            if gm.department_id and (gm.department_id, gm.relation) not in seen_d:
                has = db.scalar(select(m.UserDepartmentScope).where(
                    m.UserDepartmentScope.user_id == user.id, m.UserDepartmentScope.department_id == gm.department_id,
                    m.UserDepartmentScope.relation == gm.relation))
                if not has:
                    db.add(m.UserDepartmentScope(user_id=user.id, department_id=gm.department_id,
                                                 relation=gm.relation, source=role_src_grp))
                seen_d.add((gm.department_id, gm.relation))
            if gm.division_id and gm.division_id not in seen_v:
                has = db.scalar(select(m.UserDivisionScope).where(m.UserDivisionScope.user_id == user.id,
                                                                  m.UserDivisionScope.division_id == gm.division_id))
                if not has:
                    db.add(m.UserDivisionScope(user_id=user.id, division_id=gm.division_id, source=role_src_grp))
                seen_v.add(gm.division_id)
            report["groups_matched"].append({"group": gm.group_name, "role": gm.role.key,
                                             "department_id": gm.department_id, "division_id": gm.division_id})
    db.flush()
    db.expire(user)
    report["resolved"] = bool(existing)
    return report
