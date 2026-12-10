import asyncio

from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context
from app.core.config import get_config
from app.core.db import Base

# Import every model module so its tables are registered on Base.metadata.
from app.modules.activity import models as _activity  # noqa: F401
from app.modules.auth import models as _auth  # noqa: F401
from app.modules.clients import models as _clients  # noqa: F401
from app.modules.files import models as _files  # noqa: F401
from app.modules.finance import models as _finance  # noqa: F401
from app.modules.integrations import models as _integrations  # noqa: F401
from app.modules.leads import models as _leads  # noqa: F401
from app.modules.projects import models as _projects  # noqa: F401
from app.modules.proposals import models as _proposals  # noqa: F401
from app.modules.reminders import models as _reminders  # noqa: F401
from app.modules.reference import models as _reference  # noqa: F401
from app.modules.settings import models as _settings  # noqa: F401
from app.modules.tasks import models as _tasks  # noqa: F401
from app.modules.time import models as _time  # noqa: F401

target_metadata = Base.metadata


def _run(connection) -> None:  # type: ignore[no-untyped-def]
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def _run_online() -> None:
    engine = create_async_engine(get_config().database_url)
    async with engine.connect() as connection:
        await connection.run_sync(_run)
    await engine.dispose()


asyncio.run(_run_online())
