from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.engine import make_url
from app.config import settings

url = make_url(settings.DATABASE_URL_POOLED)
url = url.set(drivername="postgresql+asyncpg").difference_update_query(["sslmode", "channel_binding"])

engine = create_async_engine(
    url,
    echo=True,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=5,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)

async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        yield session