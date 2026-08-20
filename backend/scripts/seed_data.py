from app.core.config import get_settings
from app.database import Database
from app.services.demo_seed import seed_demo_hospitals


def main() -> None:
    database = Database(get_settings())
    try:
        with database.session_factory() as session:
            seed_demo_hospitals(session)
    finally:
        database.dispose()


if __name__ == "__main__":
    main()
