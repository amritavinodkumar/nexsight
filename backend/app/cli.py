"""Management commands:  python -m app.cli init | seed-demo | process | escalate | purge"""
import json, sys, time
from .core.db import init_db, SessionLocal


def main(argv: list[str]) -> None:
    cmd = argv[0] if argv else "help"
    if cmd == "init":
        init_db()
        from .seed.demo import ensure_reference_data
        with SessionLocal() as db:
            ensure_reference_data(db)
            db.commit()
        print("database initialised")
    elif cmd == "seed-demo":
        from .core.config import get_settings
        if not get_settings().demo_mode:
            print("Demonstration mode is disabled (NEXSIGHT_DEMO_MODE=false); not seeding synthetic data.")
            return
        init_db()
        from sqlalchemy import select, func
        from .core import models as m
        from .seed.demo import seed_demo
        t = time.time()
        with SessionLocal() as db:
            if "--if-empty" in argv and db.scalar(select(func.count(m.Message.id)).where(m.Message.is_demo.is_(True))):
                print("Demonstration data already present; skipping.")
                return
            stats = seed_demo(db)
        print(json.dumps(stats, default=str), f"{time.time() - t:.1f}s")
    elif cmd == "process":
        from .ai.pipeline import process_pending
        with SessionLocal() as db:
            print(process_pending(db, full="--full" in argv))
    elif cmd == "escalate":
        from .services.notify import run_escalations
        with SessionLocal() as db:
            print("escalated", run_escalations(db))
    elif cmd == "purge":
        from .services.retention import purge_expired
        with SessionLocal() as db:
            print(purge_expired(db))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
