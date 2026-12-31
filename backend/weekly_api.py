"""Alternate entry point preserving all existing POSHIKA endpoints."""

from fastapi import Depends
from nutrition_api import app
from auth_routes import check_origin
from poshika_preview import router

app.include_router(router, dependencies=[Depends(check_origin)])
