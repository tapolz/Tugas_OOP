from dataclasses import dataclass

import pytest

from app.auth.policy import PolicyError, UserPolicy
from app.auth.roles import Role


@dataclass
class Acc:
  id: int
  role: Role
  is_active: bool = True


SUPER = Acc(1, Role.SUPER_ADMIN)
ADMIN = Acc(2, Role.ADMIN)
ADMIN2 = Acc(3, Role.ADMIN)
USER = Acc(4, Role.USER)
USER2 = Acc(5, Role.USER)


def test_role_baru_default_user():
  assert UserPolicy.check_create(ADMIN) is Role.USER


def test_super_admin_boleh_buat_admin():
  assert UserPolicy.check_create(SUPER, Role.ADMIN) is Role.ADMIN


def test_admin_boleh_buat_user():
  assert UserPolicy.check_create(ADMIN, Role.USER) is Role.USER


def test_admin_tidak_boleh_buat_admin():
  with pytest.raises(PolicyError):
    UserPolicy.check_create(ADMIN, Role.ADMIN)


@pytest.mark.parametrize("actor", [SUPER, ADMIN])
def test_tidak_ada_yang_boleh_buat_super_admin(actor):
  with pytest.raises(PolicyError):
    UserPolicy.check_create(actor, Role.SUPER_ADMIN)


@pytest.mark.parametrize("role", [None, Role.USER])
def test_user_tidak_boleh_buat_akun(role):
  with pytest.raises(PolicyError):
    UserPolicy.check_create(USER, role)


def test_akun_nonaktif_ditolak():
  with pytest.raises(PolicyError):
    UserPolicy.check_create(Acc(9, Role.ADMIN, is_active=False), Role.USER)


def test_super_admin_boleh_naikkan_user_jadi_admin():
  UserPolicy.check_change_role(SUPER, USER, Role.ADMIN)


def test_super_admin_boleh_turunkan_admin_jadi_user():
  UserPolicy.check_change_role(SUPER, ADMIN, Role.USER)


def test_admin_tidak_boleh_naikkan_user_jadi_admin():
  with pytest.raises(PolicyError):
    UserPolicy.check_change_role(ADMIN, USER, Role.ADMIN)


def test_admin_tidak_boleh_ubah_admin_lain():
  with pytest.raises(PolicyError):
    UserPolicy.check_change_role(ADMIN, ADMIN2, Role.USER)


def test_super_admin_tidak_tersentuh():
  with pytest.raises(PolicyError):
    UserPolicy.check_change_role(ADMIN, SUPER, Role.USER)
  with pytest.raises(PolicyError):
    UserPolicy.check_set_active(ADMIN, SUPER, False)
  with pytest.raises(PolicyError):
    UserPolicy.check_delete(ADMIN, SUPER)


@pytest.mark.parametrize("akun", [ADMIN, SUPER])
def test_tidak_bisa_ubah_role_sendiri(akun):
  with pytest.raises(PolicyError):
    UserPolicy.check_change_role(akun, akun, Role.USER)


@pytest.mark.parametrize("akun", [ADMIN, SUPER])
def test_tidak_bisa_nonaktifkan_diri_sendiri(akun):
  with pytest.raises(PolicyError):
    UserPolicy.check_set_active(akun, akun, False)


def test_admin_boleh_nonaktifkan_user():
  UserPolicy.check_set_active(ADMIN, USER, False)


def test_admin_tidak_boleh_nonaktifkan_admin():
  with pytest.raises(PolicyError):
    UserPolicy.check_set_active(ADMIN, ADMIN2, False)


def test_super_admin_boleh_nonaktifkan_admin():
  UserPolicy.check_set_active(SUPER, ADMIN, False)


def test_admin_boleh_hapus_user():
  UserPolicy.check_delete(ADMIN, USER)


def test_admin_tidak_boleh_hapus_admin():
  with pytest.raises(PolicyError):
    UserPolicy.check_delete(ADMIN, ADMIN2)


def test_admin_boleh_tugaskan_kamera_ke_user():
  UserPolicy.check_assign_cameras(ADMIN, USER)


@pytest.mark.parametrize("actor,target", [(USER, USER2), (ADMIN, ADMIN2)])
def test_penugasan_kamera_ditolak(actor, target):
  with pytest.raises(PolicyError):
    UserPolicy.check_assign_cameras(actor, target)

@pytest.mark.parametrize("akun", [SUPER, ADMIN, USER])
def test_edit_profil_diri_sendiri_boleh(akun):
  UserPolicy.check_edit_profile(akun, akun)


def test_edit_profil_orang_lain():
  UserPolicy.check_edit_profile(ADMIN, USER)
  UserPolicy.check_edit_profile(SUPER, ADMIN)
  with pytest.raises(PolicyError):
    UserPolicy.check_edit_profile(ADMIN, ADMIN2)
  with pytest.raises(PolicyError):
    UserPolicy.check_edit_profile(ADMIN, SUPER)
  with pytest.raises(PolicyError):
    UserPolicy.check_edit_profile(USER, USER2)
