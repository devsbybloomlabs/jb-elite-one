"""MCP both ways (P26C): the JB Elite One MCP server, personal access tokens and the Control Room routes, as one router."""

from fastapi import APIRouter

from . import admin, server, tokens

router = APIRouter()
router.include_router(server.router)
router.include_router(tokens.router)
router.include_router(admin.router)
