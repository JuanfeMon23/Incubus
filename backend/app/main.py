"""App FastAPI de Incubus: registra routers, CORS y la integracion con Leo."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import socketio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from leo_sdk import leo_router

from app.core import runtime_settings
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.health import router as health_router
from app.core.leo import auth
from app.core.realtime import QUEUE_NAMESPACE, sio
from app.core.trace import RequestIdMiddleware
from app.modules.activation.router import router as activation_router
from app.modules.catalog_client.client import close_token_provider
from app.modules.catalogs.router import legacy_router as legacy_catalogs_router
from app.modules.catalogs.router import router as catalogs_api_router
from app.modules.orders.router import catalog_router
from app.modules.orders.router import router as orders_router
from app.modules.queue.router import catalogs_router, patients_router, queue_router
from app.modules.queue.socket_handlers import QueueNamespace
from app.modules.queue_admin.router import router as queue_admin_router
from app.modules.results.router import (
    delivery_router,
    lab_router,
    results_router,
    validators_router,
)
from app.modules.settings.router import settings_router

queue_namespace = QueueNamespace(QUEUE_NAMESPACE)
log = logging.getLogger(__name__)


async def _sweep_expired_sockets() -> None:
    """Desconecta sockets con el access token vencido (sin llamar a Leo)."""
    while True:
        # Se lee en cada ciclo: un cambio en Ajustes aplica sin reiniciar.
        await asyncio.sleep(await runtime_settings.get("realtime.sweep_seconds"))
        try:
            await queue_namespace.disconnect_expired()
        except Exception:
            log.exception("Fallo el barrido de sockets vencidos.")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Falla al arrancar si algun `require_action` usa un tag sin declarar. La
    # sincronizacion con Leo NO va aqui (ver `python -m app.core.leo_sync`).
    auth.check_catalog()
    await runtime_settings.sync_on_startup()
    sweeper = asyncio.create_task(_sweep_expired_sockets())
    try:
        yield
    finally:
        sweeper.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await sweeper
        await close_token_provider()
        await auth.aclose()


app = FastAPI(title="Incubus API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "OPTIONS"],
    # `DPoP`: prueba de posesion de la sesion de Leo en cada peticion.
    allow_headers=["Content-Type", "DPoP", "Authorization", "X-Request-ID"],
)

app.add_middleware(RequestIdMiddleware)
register_exception_handlers(app)
auth.install(app)  # errores de Leo con el formato {code, message, details}
app.include_router(leo_router(auth))  # /auth/login /callback /me /activity /logout

app.include_router(health_router, prefix="/api/v1")
app.include_router(catalogs_router, prefix="/api/v1")
app.include_router(legacy_catalogs_router, prefix="/api/v1")
app.include_router(catalogs_api_router, prefix="/api/v1/catalogs")
app.include_router(patients_router, prefix="/api/v1/patients")
app.include_router(queue_router, prefix="/api/v1/queue")
app.include_router(queue_admin_router, prefix="/api/v1/queue-admin")
app.include_router(settings_router, prefix="/api/v1/settings")
app.include_router(orders_router, prefix="/api/v1/orders")
app.include_router(catalog_router, prefix="/api/v1/catalog")
app.include_router(validators_router, prefix="/api/v1/catalog")
app.include_router(lab_router, prefix="/api/v1/lab")
app.include_router(results_router, prefix="/api/v1/results")
app.include_router(delivery_router, prefix="/api/v1/delivery")
app.include_router(activation_router, prefix="/api/v1/delivery")

# Socket.IO en /socket.io (namespace /queue). `app` sigue siendo la app FastAPI.
sio.register_namespace(queue_namespace)
app.mount("/socket.io", socketio.ASGIApp(sio, socketio_path=""))
