"""Salud de la API: GET barato y sin autenticacion para el healthcheck de Docker."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.exceptions import DatabaseUnavailableError

router = APIRouter(tags=["health"])


class HealthRead(BaseModel):
    status: str
    database: str


class ErrorRead(BaseModel):
    code: str
    message: str
    details: dict | list | str | None = None


async def check_database(session: AsyncSession) -> HealthRead:
    """Consulta minima a la BD, independiente de cualquier dato sembrado."""
    try:
        await session.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError) as error:
        raise DatabaseUnavailableError(
            "La base de datos no está disponible",
            details={"reason": type(error).__name__},
        ) from error
    return HealthRead(status="ok", database="ok")


@router.get("/health", response_model=HealthRead, responses={503: {"model": ErrorRead}})
async def get_health(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> HealthRead:
    return await check_database(session)
