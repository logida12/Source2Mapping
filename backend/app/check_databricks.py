"""Try the Databricks connection: docker compose exec rainai python -m app.check_databricks

Only reads, unless --write is given: that creates an empty table in the DEV catalog and drops it again, to show that
a deployment can do its work: python -m app.check_databricks --write dw
"""
import sys
import uuid

from app.agent.inputs import InputError
from app.config import settings
from app.services import databricks, source
from app.services.databricks import DatabaseError, Databricks, quote


def main(args: list[str]) -> int:
    if not databricks.ready():
        print(databricks.problem() or "Not set up: add the RAINAI_DATABRICKS_ settings to .env, then restart the app.")
        return 1
    try:
        with Databricks() as db:
            who = db.run("SELECT current_user()").one()
            print(f"Connected as {who}.")
            for side in ("source", "target"):
                if source.catalogs(side):
                    names = [t["name"] for t in source.list_tables(db, side)]
                    print(f"{side.capitalize()} tables in {', '.join(source.catalogs(side))}: {len(names)}"
                          + (f", such as {names[0]}" if names else ". Check the permissions of this user."))
                else:
                    print(f"No {side} catalog is set.")
            if args[:1] == ["--write"] and len(args) == 2:
                for catalog in filter(None, (settings.databricks_dev_catalog, settings.databricks_test_catalog)):
                    table = quote(f"{catalog}.{args[1]}._rainai_check_{uuid.uuid4().hex[:6]}")
                    db.run(f"CREATE TABLE {table} AS SELECT 1 AS a", writes=True)
                    try:
                        db.run(f"INSERT INTO {table} (a) SELECT 2", writes=True)
                    finally:
                        db.run(f"DROP TABLE {table}", writes=True)
                    print(f"{catalog}.{args[1]}: tables can be created, loaded and dropped.")
    except (DatabaseError, InputError) as e:
        print(f"Failed: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
