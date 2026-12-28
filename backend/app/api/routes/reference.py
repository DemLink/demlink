"""Health, current user and dropdown data."""

from fastapi import APIRouter

from app.api.deps import AnyStaff, DepsParam
from app.api.schemas import AreaList, AreaOut, CentreList, CentreOut, Health, Me

router = APIRouter()


@router.get("/health", tags=["system"])
def health(deps: DepsParam) -> Health:
    config = deps.config
    return Health(now=deps.clock.now(), stage=config.stage, demo_mode=config.demo_mode)


@router.get("/me", tags=["system"])
def me(user: AnyStaff) -> Me:
    return Me(user_id=user.user_id, groups=user.groups)


@router.get("/reference/centres", tags=["reference"])
def centres(user: AnyStaff, deps: DepsParam) -> CentreList:
    return CentreList(
        items=[
            CentreOut(id=c.id, name=c.name, area_id=c.area_id, slots=list(c.slots))
            for c in deps.centres.values()
        ]
    )


@router.get("/reference/areas", tags=["reference"])
def areas(user: AnyStaff, deps: DepsParam) -> AreaList:
    return AreaList(items=[AreaOut(id=a.id, name=a.name) for a in deps.areas.areas.values()])
