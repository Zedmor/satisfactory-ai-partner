"""Bind north-line monitoring and propulsion field jobs to the verified test world."""
import fcntl
import json
import foreman as f


def bind(db):
    runs = f.RUN.parent
    read = lambda path: json.loads((runs / path).read_text())
    check = read("n3/commission/utilities-verified.json")
    f.need(len(check["gas"]["joints"]) == 18 and len(check["water"]["joints"]) == 16, "Check N3 connections")
    f.need(read("t1-propulsion/base-summary.json")["pass"], "Check propulsion gates")
    site = read("t1-propulsion/south160.json")
    f.need(len(site["deck"]) == 165 and not any(v["hit"] for v in site["deck"]), "Review deck")
    f.need(read("c5-sheets/base-summary.json")["pass"], "Check C5 gates")
    session = f.fetch("getSessionInfo")
    f.need(session["SessionName"] == "test" and not session["IsPaused"], "Check session")
    for name in f.NORTH_LINES:
        print(f.north_line(f.fetch,name))
    for key,title,rank,reason in [
        ("c5-sheets","C5 · Copper sheets for electronics and cooling",58,
         "Verify mine 515, feeder, supports, a 16 m road north of C3, and a freight path. Confirm 120 ore/min and 60 sheets/min to HM-1 under simultaneous electronics and N3 demand."),
        ("p4-turbo","T1 · Turbo motor hall and first 50 motors",62,
         "Stake west tower, check actual socket geometry and individual feet. Build the freight dock and supported deck before equipment. Verify 50 Turbo Motors for Particle Enrichment, 10 for the accelerator, then 250 for rockets."),
        ("p4-pasta-power","Pasta · Dedicated generation and accelerator feeder",65,
         "Size for the chosen clock and worst concurrent loads. Reserve 25% margin. Test the feeder under load before connecting an accelerator. Preserve circuit 8 isolation."),
    ]:
        if not f.get(db,key):
            f.add(db,key,title,rank,"field",dict(reason=reason),["p4-leading"])
    for key,line,reason in [
        ("n3-cooling","cooling","Track 3/min during shared T1 and T2 dispatch. Keep outlet 40 on N2. Complete access stairs and glazing."),
        ("n2-fusion","fusion","Reserve 100 frames for research, then 25 for the accelerator, 100 for cubes and 250 for rockets."),
        ("p4-nitrogen",None,"Verify both local consumers under simultaneous load. N1 outlet 40 feeds N2 and outlet 42 feeds N3."),
        ("p4-powder",None,"Survey pure Copper Ore node 514. Leave 515 for sheets. Use a dedicated Mk.2 miner, eight smelters at 30/min and 40 powder/min. Validate rail and power before construction."),
    ]:
        job=f.get(db,key)
        f.need(job and job["kind"]=="field","Check "+key)
        if job["state"] not in ("waiting","queued"):
            continue
        params=json.loads(job["params"])
        params["reason"]=reason
        if line:
            params["observe"]=line
        db.execute("update jobs set params=? where id=?",(json.dumps(params),key))


if __name__ == "__main__":
    with (f.HOME/"queue.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        db=f.open_db(f.HOME)
        with db:
            db.execute("begin immediate")
            bind(db)
