# Shell kit catalog (what the generator can choose)

Module: "SFS Foundry x3", 3 foundries making steel ingots. Footprint 32 m wide (X) × 16 m deep (Y), 9 m tall, flat frame roof.
The **front** face (+Y) is the belt side: inputs and outputs connect at ground level (about 1 m high), so the front **lower** tier must stay passable for belts. Use "open" or "Gate". The back and sides have no ports.
The module sits in a row of identical modules along a road that runs in front of it.

Faces are split into 8 m bays: front and back have 4 bays, each side has 2. Each bay has a **lower** (0–4 m) and an **upper** (4–8 m) tier. A tier is an array of pieces repeated across the bays, e.g. ["Concrete","Window_04"] alternates.
Pieces (8 m × 4 m walls):
- Concrete: solid light-grey concrete
- Window_01: concrete with one large window
- Window_04: concrete with a band of smaller windows
- Gate: concrete with a vehicle and belt gate opening
- Ficsit: FICSIT-style off-white panel wall
- open: no wall
band (1 m cap at 8–9 m, all faces): Orange (FICSIT orange) | Concrete | Steel (dark grey) | none
floor (8 m × 1 m foundation plinth under the module): Concrete | Asphalt | none
pilasters: vertical yellow painted beams at every 8 m joint, outside the wall line (true or false)
signs (dark sign panels on the front face): title and subtitle (on the band or at mid height), foreground and background hex colours, up to 3 port tags at 3 m high (left, center or right). Tags at left and right sit above the outer bays; center sits above the middle.
More pieces cost more materials. Fewer pieces are cheaper.
