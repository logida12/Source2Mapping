from fastapi import APIRouter

from app.api.routes import connections, deployments, environments, library, mapping_jobs, specs

api_router = APIRouter()
api_router.include_router(connections.router, prefix="/connections", tags=["connections"])
api_router.include_router(mapping_jobs.router, prefix="/mapping-jobs", tags=["mapping-jobs"])
api_router.include_router(specs.router, prefix="/specs", tags=["specs"])
api_router.include_router(environments.router, prefix="/environments", tags=["environments"])
api_router.include_router(deployments.router, prefix="/deployments", tags=["deployments"])
api_router.include_router(library.router, prefix="/library", tags=["library"])
