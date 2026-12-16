from app.auth.roles import Role, Permission, permissions_of, has_permission

print(Role.SUPER_ADMIN.outranks(Role.ADMIN))
print(Role.ADMIN.outranks(Role.ADMIN))
print(Role.ADMIN.outranks(Role.USER))
print(Role.USER.outranks(Role.ADMIN))
print(has_permission(Role.USER, Permission.EXPORT_HISTORY))
print(has_permission(Role.USER, Permission.DELETE_HISTORY))
print(has_permission(Role.ADMIN, Permission.MANAGE_ADMINS))
print(has_permission(Role.SUPER_ADMIN, Permission.MANAGE_ADMINS))
print(sorted(p.value for p in permissions_of(Role.USER)))
