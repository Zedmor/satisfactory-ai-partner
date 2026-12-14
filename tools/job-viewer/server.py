"""Read-only home viewer. The worker and the authenticated bot own all writes."""
import argparse
import json
import mimetypes
import re
import shutil
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent / "planner/runs"
DB = Path.home() / ".local/share/satisfactory-pilot/jobs/jobs.sqlite"
UUID = r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}"
PORT = 8650
MEDIA = {
    **{area: ["site-cad/site-plan.png", "site-cad/site-plan.dxf"] + [
        f"production/F-{area.upper()}/cad/{drawing}.{suffix}"
        for drawing in ("ga-L1", "model-3d", "pfd") for suffix in ("png", "dxf")
    ] for area in ("t1", "t2", "c5", "c6", "c7")},
    "n3": ["site-cad/N3-shift.png", "site-cad/N3-dispatch.png", "site-cad/N3-shift.dxf", "site-cad/N3-operating.png", "site-cad/N3-operating.dxf", "commission/N3-startup.png", "site-cad/N3-survey.png", "commission/N3-running.png", "commission/N3-blender.png", "site-cad/N3-access.png", "commission/N3-hall.png", "site-cad/N3-access.dxf", "site-cad/N3-flow.png", "commission/N3-water.png", "commission/N3-duty.png",
           "production/F-N3/cad/ga-L1.png", "production/F-N3/cad/model-3d.png", "production/F-N3/cad/pfd.png",
           "production/F-N3/cad/ga-L1.dxf", "production/F-N3/cad/model-3d.dxf", "production/F-N3/cad/pfd.dxf", "commission/N3-aerial.png", "site-cad/N3-flow.dxf", "site-cad/N3-survey.dxf"],
    "leading": ["commission/leading-receipt.png", "commission/leading-paid.png", "commission/leading-unlocked.png", "commission/leading-selected.png"],
    "propulsion": ["commission/engines.png", "commission/engines-view.png"],
    "hazmat": ["commission/P1-protection.png", "commission/P1-walks.png", "commission/P1-walks.dxf", "commission/P1-tractor.png", "commission/P1-landing.png", "commission/P1-deck.png"],
    "g6": ["site-cad/G6.png", "commission/G6-station.png", "site-cad/G6.dxf"],
    "g5": ["site-cad/G5.png", "site-cad/G5.dxf", "commission/g5-results.png", "commission/g5-view.png", "commission/Main-reserve.png",
           "site-cad/C8-feeder.png", "site-cad/C8-feeder.dxf", "commission/Extended-reserve.png"],
    "phase5": ["site-cad/Eastern-survey.png", "site-cad/Eastern-survey.dxf"],
    "matter": ["site-cad/Tier9-nitrogen.png", "site-cad/Tier9-nitrogen.dxf"],
    "n2": ["site-cad/N2.png", "site-cad/N2.dxf", "commission/n2-cutaway.png", "commission/n2-results.png",
           "production/F-N2/cad/ga-L1.png", "production/F-N2/cad/model-3d.png", "production/F-N2/cad/pfd.png"],
    "c4": ["site-cad/C4.png", "site-cad/C4.dxf", "commission/c4-cutaway.png", "commission/c4-results.png",
           "production/F-C4/cad/ga-L1.png", "production/F-C4/cad/model-3d.png", "production/F-C4/cad/pfd.png"],
    "c3": ["site-cad/C3.png", "site-cad/C3.dxf", "commission/c3-cutaway.png", "commission/c3-results.png",
           "production/F-C3/cad/ga-L1.png", "production/F-C3/cad/model-3d.png", "production/F-C3/cad/pfd.png"],
    "r3": ["commission/r3-results.png", "commission/plant.png", "commission/stair.png", "commission/r3-cutaway.png", "site-cad/R3.png", "site-cad/R3.dxf", "production/F-R3/cad/ga-L1.png",
           "production/F-R3/cad/model-3d.png", "production/F-R3/cad/pfd.png"],
    "n1": ["commission/n1-well.png", "site-cad/N1.png", "site-cad/N1.dxf"],
    "w1": ["commission/w1-east.png", "site-cad/W1.png", "site-cad/W1.dxf", "commission/w1-interior.png", "commission/w1-north.png", "commission/w1-rock.png"],
    "c1": ["commission/c1-overview.png", "site-cad/C1.png", "site-cad/C1.dxf", "commission/c1-stair.png"],
    "c2": ["commission/c2-overview.png", "site-cad/C2.png", "site-cad/C2.dxf", "commission/c2-rate.png"],
    "r1": ["commission/interior.png", "site-cad/site-plan.png", "commission/stock-board.png"],
    "power": ["commission/south-deck.png", "site-cad/G3.png", "site-cad/G3.dxf"],
    "r2": ["commission/r2-overview.png", "site-cad/R2.png", "site-cad/R2.dxf", "commission/r2-bridge.png"],
    "oil": ["commission/O2B-operating.png", "site-cad/O2B.png", "commission/O2B-duty.png", "commission/O2B-plant.png",
            "site-cad/O2B-feeder.png", "commission/O2B-towers.png", "site-cad/O2B.dxf", "site-cad/O2B-feeder.dxf", "site-cad/O2-ramp.png", "site-cad/O2-startup.png", "site-cad/O2-G4.png", "site-cad/O2-G4.dxf",
            "commission/o2-main.png", "site-cad/O2-main.png", "site-cad/O2-main.dxf",
            "commission/o2-process.png", "site-cad/O2-plant.png", "site-cad/O2-plant.dxf",
            "commission/o2-frame.png", "commission/o2-source.png", "site-cad/O2.png", "site-cad/O2.dxf",
            "site-cad/O2-survey.png", "site-cad/O2-survey.dxf"],
    "e1": ["commission/E1-deliveries.png", "commission/exterior.png", "production/F-E1/cad/E1-survey.png", "production/F-E1/cad/E1-survey.dxf", "commission/magnet-line.png", "commission/north-inlet.png"],
    "p1": ["site-cad/site-plan.png", "site-cad/P1-feeder.png", "site-cad/P1-water.png", "site-cad/P1-freight.png", "site-cad/P1-bauxite.png"],
    "l1": ["site-cad/site-plan.png", "site-cad/site-plan.dxf", "site-cad/site-plan-detail-a.png"],
    "l2": ["region-map.png", "region-map.dxf"],
}
MEDIA["c8"] = ["commission/C8-supplied.png", "site-cad/C8-field.png", "commission/C8-ring.png", "commission/C8-curve.png", "site-cad/C8-field.dxf"]
MEDIA["c7"][:0] = ["site-cad/C7-field.png", "commission/Shared-dispatch.png", "commission/C7-dock.png", "commission/C7-aisle.png", "site-cad/C7-field.dxf"]
MEDIA["c6"][:0] = ["site-cad/C6-supply.png", "site-cad/C6-supply.dxf", "commission/C6-dispatch.png", "site-cad/C6-survey.png", "commission/Particle-paid.png", "commission/C6-powder.png", "commission/C6-mine.png", "commission/C6-hall.png", "commission/miners.png", "site-cad/C6-survey.dxf"]
MEDIA["c5"][:0] = ["site-cad/C5-services.png", "commission/C5-hall.png", "site-cad/C5-services.dxf"]
MEDIA["t1"][:0] = ["commission/T1-exterior.png", "commission/T1-docks.png", "commission/T1-belts.png"]
MEDIA["t2"][:0] = ["commission/T2-exterior.png", "commission/T2-docks.png", "commission/T2-lines.png"]
for bay in ("t1", "t2"):
    MEDIA[bay][:0] = ["site-cad/Propulsion.png", "site-cad/Propulsion.dxf"]
FILES = {}
for area, paths in MEDIA.items():
    root = RUNS / {"c8": "c8-accelerator", "c7": "c7-cubes", "c6": "c6-powder", "c5": "c5-sheets", "t1": "t1-propulsion", "t2": "t1-propulsion", "power": "r1", "oil": "o2", "hazmat": "p1", "leading": "e1"}.get(area, area)
    for name in paths:
        source = RUNS / "phase5" if area == "matter" else root
        if area == "oil":
            if name.startswith("site-cad/O2-survey."):
                source = RUNS / "r2"
            elif Path(name).stem.split("-")[0] == "O2B":
                source = RUNS / "o2b"
        path = source / name
        if path.is_file() and path.resolve().is_relative_to(RUNS.resolve()):
            FILES[f"/field/{area}/{path.name}"] = path


def site(key):
    if key == "p5-grid":
        return "g5"
    if key in ("p5-handover", "p5-matter", "p5-components"):
        return "matter"
    if key in ("p5-rail", "p5-copper", "p5-sam", "p5-aluminum", "p5-stock"):
        return "phase5"
    if key in ("p4-pasta", "p4-pasta-power"):
        return "c8"
    if key == "p4-cubes":
        return "c7"
    if key in ("p4-powder", "p4-particle"):
        return "c6"
    if key == "c5-sheets":
        return "c5"
    if key == "p4-turbo":
        return "t1"
    if key == "p4-rockets":
        return "t2"
    if key == "p4-engines":
        return "propulsion"
    if key == "p0-hazmat":
        return "hazmat"
    if key == "g6-east":
        return "g6"
    if key in ("p4-grid-reserve", "g5-plateau"):
        return "g5"
    if key in ("n3-cooling","n3-water"):
        return "n3"
    if key == "n2-fusion":
        return "n2"
    if key == "c4-steel-pipe":
        return "c4"
    if key == "c3-frames":
        return "c3"
    if key == "r3-boards":
        return "r3"
    if key.startswith("o2-"):
        return "oil"
    if key == "p4-nitrogen":
        return "n1"
    if key.startswith("w1-") or "wiring" in key:
        return "w1"
    if key in ("p0-stability","p1-generation","p4-south-g3","grid8-water","p1-grid"):
        return "power"
    if key.startswith("p4-"):
        part = key.split("-")[1]
        return {"leading":"leading","electronics":"r2","radio":"r1","resin":"oil","oil":"oil","c1":"c1","c2":"c2",
                "mfg":"e1","ads":"e1","elevator":"e1","rods":"e1"}.get(part)
    if key.startswith(("l2-", "rail", "station-", "platform-")):
        return "l2"
    if key.startswith("p1-"):
        return "p1"
    if key in ("hm1","access-clear","service-walk","f1x"):
        return "l1"


def read_queue(path=DB):
    with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=2) as db:
        db.row_factory = sqlite3.Row
        db.execute("begin")
        settings = dict(db.execute("select key,v from settings where key in ('paused','worker','heartbeat')"))
        rows = []
        # Keep the worker's FIFO tie-break for equal priorities. For completed
        # jobs use the transition into done, ignoring later receipt edits.
        for r in db.execute("""
            with transitions as (
                select job, state, at, rowid as seq,
                       lag(state) over (partition by job order by rowid) as previous
                from events
            ), completions as (
                select job, at, max(seq) as seq from transitions
                where state='done' and previous is not 'done' group by job
            )
            select j.*, case when j.state='done' then coalesce(c.at,j.changed) end as completed
            from jobs j left join completions c on j.id=c.job and j.state='done'
            order by case j.state when 'cancelled' then 2 when 'done' then 1 else 0 end,
                     completed desc, c.seq desc, j.rank, j.rowid
        """):
            item = {k:r[k] for k in ("id","state","title","rank","kind","changed","note")}
            if r["state"] == "done":
                item["completed"] = r["completed"]
            p = json.loads(r["params"])
            item["deps"] = json.loads(r["requires"])
            item["area"] = site(r["id"])
            if r["kind"]=="stamp":
                item.update(stamp={k:p[k] for k in ("pose","name","cost") if k in p})
            elif r["kind"]=="field":
                item["reason"] = p.get("reason","")
            rows.append(item)
        complete = {r["id"] for r in rows if r["state"]=="done"}
        for r in rows:
            r["blocked"] = [d for d in r["deps"] if d not in complete]
        return dict(heartbeat=int(settings.get("heartbeat",0)),worker=settings.get("worker","starting"),
                    paused=settings.get("paused")=="1",jobs=rows)


def history(key, path=DB):
    with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=2) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(
            "select state,note,at from events where job=? order by rowid desc limit 60",(key,))]


def designs():
    rows=[]
    for f in (RUNS/"designer").glob("*/job.json"):
        if not re.fullmatch(UUID, f.parent.name) or not f.resolve().is_relative_to(RUNS.resolve()):
            continue
        try:
            j=json.loads(f.read_bytes())
            if j["id"]==f.parent.name:
                rows.append(dict(id=j["id"],title=j.get("title") or j["id"],status=j["status"],
                                 detail=j.get("detail",""),changed=int(f.stat().st_mtime)))
        except (OSError,ValueError,KeyError):
            continue
    return sorted(rows,key=lambda j:-j["changed"])


def elevator():
    def get(endpoint):
        with urllib.request.urlopen("http://127.0.0.1:8080/get"+endpoint,timeout=1.8) as f:
            return json.load(f)
    session=get("SessionInfo")
    if session["SessionName"]!="test":
        return None
    phase=get("SpaceElevator")[0]["CurrentPhase"]
    return dict(paused=session["IsPaused"],items=[dict(name=i["Name"],total=i["TotalCost"],
                delivered=i["TotalCost"]-i["RemainingCost"]) for i in phase])


cache_lock=threading.Lock()
cache=None


def snapshot():
    global cache
    with cache_lock:
        if cache and 0 <= time.time()-cache["time"] < 8:
            return cache
        data=read_queue()
        data.update(time=int(time.time()),designs=designs(),
                    media={a:[k for k in FILES if k.startswith("/field/"+a+"/")] for a in MEDIA})
        try:
            data["elevator"]=elevator()
        except (OSError,ValueError,KeyError,IndexError,TypeError):
            data["elevator"]=None
        cache=data
        return data


def allowed(peer, host, home, port):
    if peer!="127.0.0.1":
        return False
    if not home:
        return host in {"localhost:"+str(PORT),"127.0.0.1:"+str(PORT),"localhost:"+str(port),"127.0.0.1:"+str(port)}
    if host!=home["address"]+":"+str(port-1):
        return False
    # A laptop can join a different wireless network with the same private addresses.
    return any(line.split()[0]==home["gateway"] and line.split()[3].lower()==home["router"].lower()
               and line.split()[2]!="0x0" for line in Path("/proc/net/arp").read_text().splitlines()[1:] if len(line.split())>=6)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a):
        return None


proxy=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect)
class Viewer(BaseHTTPRequestHandler):
    server_version="Foreman"
    sys_version=""

    def log_message(self,*a):
        pass

    def reply(self,body,mime="text/plain",status=200,attachment=False,cacheable=False):
        if isinstance(body,str):
            body=body.encode()
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Cache-Control","private, max-age=120" if cacheable else "no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'none'; base-uri 'none'; frame-ancestors 'none'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; form-action 'none'")
        if attachment:
            self.send_header("Content-Disposition","attachment")
        if isinstance(body,bytes):
            self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        if self.command!="HEAD":
            if isinstance(body,bytes):
                self.wfile.write(body)
            else:
                shutil.copyfileobj(body,self.wfile)

    def api(self,data):
        self.reply(json.dumps(data),"application/json")

    def design(self,path,query):
        parts=path.split("/")
        if (len(parts)<4 or not re.fullmatch(UUID,parts[2]) or
                any(s in (".","..","") for s in parts[3:] if len(parts)>4) or
                re.search(r'[\x00-\x1f\\?#%]',path) or query not in ("","download=1")):
            return self.reply("Unknown artifact",status=404)
        url="http://127.0.0.1:3031"+urllib.parse.quote(path)
        page=len(parts)==4 and parts[-1]==""
        if not page and path.endswith("/"):
            return self.reply("Missing file",status=404)
        with proxy.open(url,timeout=20) as upstream:
            mime=upstream.headers.get_content_type()
            if page:
                doc=upstream.read().decode()
                doc=re.sub(r'<a href="[^"]+">Grafana · Blueprint Designer</a>',
                           '<a href="/#designs">← Foreman queue</a>',doc)
                if 'src="/preview.js"' not in doc:
                    doc=doc.replace("</head>",'<link rel="icon" href="data:,"><link rel="stylesheet" href="/preview.css"><script defer src="/preview.js"></script></head>')
                return self.reply(doc,"text/html; charset=utf-8")
            inline=mime in ("image/jpeg","image/png","image/webp","application/json","text/plain","application/pdf")
            return self.reply(upstream,mime,attachment=bool(query) or not inline)

    def do_GET(self):
        try:
            if not allowed(self.client_address[0], self.headers.get("Host"), self.server.home, self.server.server_port):
                return self.reply("Home network only",status=403)
            url=urllib.parse.urlsplit(self.path)
            path=urllib.parse.unquote(url.path)
            if url.netloc or url.scheme or len(path)>900:
                return self.reply("Bad request",status=400)
            if path=="/api/board":
                return self.api(snapshot())
            if re.fullmatch("/api/history/[a-z0-9-]{1,54}",path):
                return self.api(history(path.rsplit("/",1)[-1]))
            if path.startswith("/jobs/"):
                return self.design(path,url.query)
            if path in FILES:
                with FILES[path].open("rb") as f:
                    return self.reply(f,mimetypes.guess_type(path)[0] or "application/octet-stream",cacheable=True)
            if path in ("/","/app.js","/style.css","/preview.js","/preview.css"):
                f=HERE/"web"/("index.html" if path=="/" else path[1:])
                return self.reply(f.read_bytes(),mimetypes.guess_type(f.name)[0]+"; charset=utf-8")
            self.reply("Unknown page",status=404)
        except (BrokenPipeError,ConnectionResetError):
            return
        except urllib.error.HTTPError as e:
            self.reply("Artifact unavailable",status=e.code if e.code in (403,404) else 502)
        except (OSError,sqlite3.Error,ValueError):
            self.reply("Source unavailable",status=503)

    do_HEAD=do_GET

    def do_POST(self):
        self.reply("Read only",status=405)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--home",type=Path)
    p.add_argument("--port",type=int,default=PORT)
    options=p.parse_args()
    home=json.loads(options.home.read_bytes()) if options.home else None
    server=ThreadingHTTPServer(("127.0.0.1",options.port+2 if home else options.port),Viewer)
    server.home=None
    if home:
        # Windows forwards only the LAN listener to this separate loopback socket.
        remote=ThreadingHTTPServer(("127.0.0.1",options.port+1),Viewer)
        remote.home=home
        threading.Thread(target=remote.serve_forever,daemon=True).start()
    server.serve_forever()


if __name__=="__main__":
    main()
