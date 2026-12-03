import logging

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from pathlib import Path
from opendatalake.config.settings import Settings
from opendatalake.database.models.base import Base

# Import models so SQLAlchemy registers them.
from opendatalake.database.models.event import Event
from opendatalake.database.models.dim_date import DimDate
from opendatalake.database.models.dim_venue import DimVenue
from opendatalake.database.models.dim_category import DimCategory
from opendatalake.database.models.fact_events import FactEvent

logger = logging.getLogger(__name__)

'''
What is pool_pre_ping=True?
Before SQLAlchemy reuses a pooled connection, it verifies that the connection is still alive. 
That helps recover from stale or disconnected connections without making repositories handle that concern.
'''
def create_database_engine(settings: Settings) -> Engine:
    logger.info("Creating PostgreSQL database engine")

    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
    )

def create_session_factory(engine: Engine,) -> sessionmaker[Session]:
    return sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

def create_database_tables(engine: Engine) -> None:
    logger.info("Initializing PostgreSQL database schema")

    with engine.begin() as connection:
        connection.execute(text("CREATE SCHEMA IF NOT EXISTS analytics"))

    logger.info("Creating database tables if they do not exist")
    Base.metadata.create_all(bind=engine)

# Create the materialized-view initialization function
def create_materialized_views(engine: Engine) -> None:
    logger.info("Initializing PostgreSQL materialized views")

    sql_directory = Path(__file__).resolve().parents[3] / "sql" / "materialized_views"

    view_files = [
        "event_counts_by_city_and_month.sql",
        "top_categories_by_city.sql",
    ]

    with engine.begin() as connection:
        for filename in view_files:
            view_name = filename.removesuffix(".sql")

            exists = connection.execute(
                text("""
                    SELECT EXISTS (
                        SELECT 1
                        FROM pg_matviews
                        WHERE schemaname = 'analytics'
                            AND matviewname = :view_name
                    )
                """),
                {"view_name": view_name},
            ).scalar_one()

            if exists:
                logger.info("Materialized view already exists: %s", view_name)
                continue

            sql = (sql_directory / filename).read_text()
            connection.execute(text(sql))

            logger.info("Created materialized view: %s", view_name)