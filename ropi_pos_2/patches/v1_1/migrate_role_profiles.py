from ropi_pos_2.install import ensure_default_role_profiles, ensure_roles
from ropi_pos_2.provisioning import migrate_existing_user_access_profiles


def execute() -> None:
	ensure_roles()
	ensure_default_role_profiles()
	migrate_existing_user_access_profiles()
