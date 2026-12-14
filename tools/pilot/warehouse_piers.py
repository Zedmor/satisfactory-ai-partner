"""Generate the pier schedule under the approved HM-1 footprint from the viewer terrain."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"planner"))
from ground import Ground

g = Ground(sys.argv[1])
points = [(x,y) for y in [-772,-796,-820,-844,-868,-892,-916,-924] for x in [996,1012,1028]]
points += [(996,-764),(1004,-764),(1028,-764)]
heights = [[x, y, round(float(g.z(x,y)),2)] for x,y in points]
Path(sys.argv[2]).write_text(json.dumps(heights,indent=1) + "\n")
