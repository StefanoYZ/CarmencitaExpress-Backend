from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.modules.users import repository as users_repository
from app.modules.users.model import InternalUser
from app.modules.users.service import get_user_permission_codes


bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> InternalUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Inicia sesión para continuar.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tu sesión ya no es válida. Vuelve a iniciar sesión.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = users_repository.get_user_by_id(db, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tu sesión ya no es válida. Vuelve a iniciar sesión.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_current_active_user(
    current_user: InternalUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InternalUser:
    if not current_user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tu cuenta está inactiva. Consulta al administrador.")
    business_roles = {"AGENCY_ADMIN", "SECRETARIA", "ESTIBA"}
    active_roles = {role.name for role in current_user.roles if role.is_active}
    if active_roles.intersection(business_roles) and current_user.agency_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El personal operativo debe estar asignado a una agencia activa.",
        )
    if active_roles.intersection(business_roles):
        from app.modules.agencies.model import Agency

        agency = db.get(Agency, current_user.agency_id)
        if agency is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="La agencia asignada no existe.")
        if not agency.is_active and active_roles.intersection({"SECRETARIA", "ESTIBA"}):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="La agencia asignada está inactiva.")
    return current_user


def require_permission(permission_code: str) -> Callable:
    def permission_dependency(current_user: InternalUser = Depends(get_current_active_user)) -> InternalUser:
        permission_codes = get_user_permission_codes(current_user)
        if permission_code not in permission_codes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"No tienes permiso para esta acción. Solicita el permiso {permission_code} al administrador.",
            )
        return current_user

    return permission_dependency


def require_role(role_name: str) -> Callable:
    normalized_role = role_name.strip().upper()

    def role_dependency(current_user: InternalUser = Depends(get_current_active_user)) -> InternalUser:
        active_roles = {
            role.name.strip().upper()
            for role in current_user.roles
            if role.is_active
        }
        if normalized_role not in active_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Esta acción requiere el rol {normalized_role}. Consulta al administrador.",
            )
        return current_user

    return role_dependency
