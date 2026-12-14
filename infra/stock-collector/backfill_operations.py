"""Optional one-off replay of recent stored telemetry, never live actor state."""

import sys
from datetime import timedelta

sys.path.insert(0, "/app")
from collector import Jsonb, database
from operations import bay_levels, by_id, machines, products


def backfill():
    # No inference for G3, the elevator, or rail payloads on earlier samples.
    with database() as db:
        first = db.execute("""SELECT min(sampled_at) FROM partner_operations
                              WHERE session_name='test' AND report ? 'playtime'""").fetchone()[
            0
        ]
        if not first:
            raise ValueError("Collect one complete report first")
        for mode in ("bays", "outputs"):
            for step in range(12):
                start = first - timedelta(minutes=30 * (step + 1))
                end = start + timedelta(minutes=30)
                if mode == "bays":
                    sql = """SELECT sampled_at,jsonb_agg(data) FROM partner_entity_history
                             WHERE session_name='test' AND url=%s AND metric='storageInv'
                             AND sampled_at>=%s AND sampled_at<%s GROUP BY 1"""
                else:
                    sql = """SELECT time AT TIME ZONE 'UTC',jsonb_agg(data) FROM partner_factory_history
                             WHERE session_name='test' AND url=%s AND metric IN ('extractor','factory')
                             AND time>=(%s AT TIME ZONE 'UTC') AND time<(%s AT TIME ZONE 'UTC') GROUP BY 1"""
                records = []
                for stamp, rows in db.execute(sql, (url, start, end)):
                    actors = by_id(rows)
                    if mode == "bays":
                        obs = bay_levels(actors)
                        if not any(b["qty"] is not None for b in obs):
                            continue
                    else:
                        obs = [
                            r
                            for r in products(list(machines(actors)))
                            if r["actual"] is not None
                        ]
                    records.append((stamp, Jsonb({mode: obs})))
                db.cursor().executemany(
                    """INSERT INTO partner_operations AS o
                    (session_name,sampled_at,report) VALUES ('test',%s,%s)
                    ON CONFLICT (session_name,sampled_at) DO UPDATE SET report=o.report||excluded.report
                    WHERE NOT o.report ? 'playtime'""",
                    records,
                )
                db.commit()
                print(mode, start, len(records), flush=True)


if __name__ == "__main__":
    import os

    url = "http://" + os.environ["FRM_HOST"] + ":" + os.environ["FRM_PORT"]
    backfill()
