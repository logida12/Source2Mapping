from fastapi import APIRouter, Depends

from app.api.routes import (
    auth,
    connections,
    deployments,
    environments,
    history,
    library,
    mapping_jobs,
    specs,
    users,
)
from app.services.auth import viewer

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])

# Everything else needs a signed-in user. Routes that change something ask for a higher role themselves.
private = APIRouter(dependencies=[Depends(viewer)])
private.include_router(connections.router, prefix="/connections", tags=["connections"])
private.include_router(mapping_jobs.router, prefix="/mapping-jobs", tags=["mapping-jobs"])
private.include_router(specs.router, prefix="/specs", tags=["specs"])
private.include_router(environments.router, prefix="/environments", tags=["environments"])
private.include_router(deployments.router, prefix="/deployments", tags=["deployments"])
private.include_router(library.router, prefix="/library", tags=["library"])
private.include_router(history.router, prefix="/history", tags=["history"])
private.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(private)
