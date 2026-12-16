from typing import Protocol

from app.auth.roles import Permission, Role, has_permission

DEFAULT_ROLE = Role.USER


class PolicyError(Exception):
  pass


class Account(Protocol):
  id: int | None
  role: Role
  is_active: bool


def _manage_permission(target_role: Role) -> Permission:
  return Permission.MANAGE_USERS if target_role is Role.USER else Permission.MANAGE_ADMINS


class UserPolicy:

  @staticmethod
  def _check_active(actor: Account) -> None:
    if not actor.is_active:
      raise PolicyError("Akun Anda tidak aktif.")

  @staticmethod
  def _is_self(actor: Account, target: Account) -> bool:
    return actor is target or (actor.id is not None and actor.id == target.id)

  @classmethod
  def _check_can_manage(cls, actor: Account, target: Account) -> None:
    cls._check_active(actor)
    if target.role is Role.SUPER_ADMIN:
      raise PolicyError("Akun Super Admin tidak bisa diubah, dinonaktifkan, atau dihapus.")
    if not actor.role.outranks(target.role):
      raise PolicyError("Anda hanya boleh mengelola akun dengan role di bawah Anda.")
    if not has_permission(actor.role, _manage_permission(target.role)):
      raise PolicyError("Anda tidak punya izin untuk mengelola akun ini.")

  @staticmethod
  def resolve_role(requested: Role | None) -> Role:
    return DEFAULT_ROLE if requested is None else requested

  @classmethod
  def check_create(cls, actor: Account, requested_role: Role | None = None) -> Role:
    role = cls.resolve_role(requested_role)
    cls._check_active(actor)
    if not actor.role.outranks(role):
      raise PolicyError("Anda hanya boleh membuat akun dengan role di bawah Anda.")
    if not has_permission(actor.role, _manage_permission(role)):
      raise PolicyError("Anda tidak punya izin untuk membuat akun ini.")
    return role

  @classmethod
  def check_change_role(cls, actor: Account, target: Account, new_role: Role) -> None:
    if cls._is_self(actor, target):
      raise PolicyError("Anda tidak bisa mengubah role akun sendiri.")
    cls._check_can_manage(actor, target)
    if not actor.role.outranks(new_role):
      raise PolicyError("Anda tidak boleh memberi role setinggi itu.")

  @classmethod
  def check_set_active(cls, actor: Account, target: Account, active: bool) -> None:
    if not active and cls._is_self(actor, target):
      raise PolicyError("Anda tidak bisa menonaktifkan akun sendiri.")
    cls._check_can_manage(actor, target)

  @classmethod
  def check_delete(cls, actor: Account, target: Account) -> None:
    if cls._is_self(actor, target):
      raise PolicyError("Anda tidak bisa menghapus akun sendiri.")
    cls._check_can_manage(actor, target)

  @classmethod
  def check_assign_cameras(cls, actor: Account, target: Account) -> None:
    cls._check_active(actor)
    if not has_permission(actor.role, Permission.ASSIGN_CAMERAS):
      raise PolicyError("Anda tidak punya izin menugaskan kamera.")
    cls._check_can_manage(actor, target)

  @classmethod
  def check_edit_profile(cls, actor: Account, target: Account) -> None:
    cls._check_active(actor)
    if cls._is_self(actor, target):
      return
    cls._check_can_manage(actor, target)
