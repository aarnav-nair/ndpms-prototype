"""Reset and re-seed the ND-PMS / PRIM demo database from a clean schema."""
from pathlib import Path
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "apps" / "api"
for p in (REPO_ROOT, API_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, SessionLocal, engine  # noqa: E402
from scripts.seed_demo_data import seed_all  # noqa: E402


def main() -> None:
    settings = get_settings()
    if settings.database_url.startswith("sqlite"):
        db_file = REPO_ROOT / "ndpms_demo.db"
        engine.dispose()
        if db_file.exists():
            db_file.unlink()
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(API_DIR),
            check=True,
        )
    else:
        Base.metadata.drop_all(bind=engine)
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(API_DIR),
            check=True,
        )

    db = SessionLocal()
    try:
        res = seed_all(db)
        print(f"Reset & seed complete: {res}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
