from enum import Enum


class Role(str, Enum):
  USER = "user"
  ADMIN = "admin"
  SUPER_ADMIN = "super_admin"

  @property
  def level(self) -> int:
    return _LEVEL[self]

  def outranks(self, other: "Role") -> bool:
    return self.level > other.level


_LEVEL = {Role.USER: 1, Role.ADMIN: 2, Role.SUPER_ADMIN: 3}


class Permission(str, Enum):
  VIEW_LIVE = "view_live"
  VIEW_HISTORY = "view_history"
  EXPORT_HISTORY = "export_history"
  VIEW_ALL_CAMERAS = "view_all_cameras"
  MANAGE_CAMERAS = "manage_cameras"
  ASSIGN_CAMERAS = "assign_cameras"
  MANAGE_USERS = "manage_users"
  DELETE_HISTORY = "delete_history"
  USE_PLAYGROUND = "use_playground"
  MANAGE_ADMINS = "manage_admins"


_USER = frozenset({
  Permission.VIEW_LIVE,
  Permission.VIEW_HISTORY,
  Permission.EXPORT_HISTORY,
})

_ADMIN = _USER | {
  Permission.VIEW_ALL_CAMERAS,
  Permission.MANAGE_CAMERAS,
  Permission.ASSIGN_CAMERAS,
  Permission.MANAGE_USERS,
  Permission.DELETE_HISTORY,
  Permission.USE_PLAYGROUND,
}

_SUPER_ADMIN = _ADMIN | {Permission.MANAGE_ADMINS}

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
  Role.USER: _USER,
  Role.ADMIN: _ADMIN,
  Role.SUPER_ADMIN: _SUPER_ADMIN,
}


def permissions_of(role: Role) -> frozenset[Permission]:
  return ROLE_PERMISSIONS[role]


def has_permission(role: Role, permission: Permission) -> bool:
  return permission in ROLE_PERMISSIONS[role]
