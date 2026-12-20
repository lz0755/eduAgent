import argparse

from modules.foundation import fixtures
from shared.foundation.config import Settings
from shared.foundation.database import check_database, connect, migration_head

LOADERS = (fixtures.populate,)


def seed(settings, *, profile="demo"):
    engine = connect(settings)
    try:
        with engine.begin() as db:
            check_database(db, settings, migration_head())
            for load in LOADERS:
                print(load.__module__, load(db, profile=profile))
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", required=True, choices=fixtures.VERSIONS)
    args = parser.parse_args()
    seed(Settings.load(), profile=args.profile)
