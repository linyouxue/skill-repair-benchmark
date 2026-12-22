---
name: geospatial-routing-data
description: Load depot/station coordinates from data.json, compute great-circle distances
  (Earth radius 3960.0), map station IDs to internal indices, and reconstruct/validate
  route travel distance from a report.
---

## Steps
1. In the terminal, confirm the input is at the default path (`/root/data.json`). If it’s not there, search quickly under `/root` first:
   ```bash
   ls -l /root/data.json || find /root -maxdepth 2 -name data.json -print
   ```
   If still not found, broaden the search:
   ```bash
   find / -name data.json 2>/dev/null | head -n 5
   ```
2. Parse `data.json` and extract the scalar parameters and per-station fields you’ll need for modeling/reporting (run as an actual terminal command, e.g., a heredoc):
   ```bash
   python - <<'PY'
   import json
   from pathlib import Path

   data_path = Path("/root/data.json")
   data = json.loads(data_path.read_text())

   K = int(data["vehicle_count"])
   Q = int(data["vehicle_capacity"])
   penalty_weight = float(data["penalty_weight"])
   depot = {"latitude": float(data["depot"]["latitude"]), "longitude": float(data["depot"]["longitude"])}

   stations_data = data["stations"]
   n = len(stations_data)

   station_ids = [int(s["id"]) for s in stations_data]
   id_to_idx = {sid: k for k, sid in enumerate(station_ids)}
   idx_to_id = {k: sid for sid, k in id_to_idx.items()}

   lat = [float(s["latitude"]) for s in stations_data]
   lon = [float(s["longitude"]) for s in stations_data]
   target = [int(s["net_rebalancing_target"]) for s in stations_data]
   initial = [int(s["initial_bikes"]) for s in stations_data]
   cap = [int(s["station_capacity"]) for s in stations_data]

   print("vehicle_count", K)
   print("vehicle_capacity", Q)
   print("penalty_weight", penalty_weight)
   print("stations", n)
   print("station_id,target", list(zip(station_ids, target)))
   PY
   ```
3. Validate coordinates are in degree ranges and keep them as floats until distance computation (convert to radians only inside the distance function).
4. Implement the required great-circle distance in miles with Earth radius exactly `3960.0`, clamping the cosine term into `[-1, 1]` to avoid `acos` domain errors.
   ```python
   import math
   R = 3960.0

   def great_circle_miles(a, b):
       deg = math.pi / 180.0
       lat1, lon1 = float(a["latitude"]), float(a["longitude"])
       lat2, lon2 = float(b["latitude"]), float(b["longitude"])

       phi1 = (90.0 - lat1) * deg
       phi2 = (90.0 - lat2) * deg
       th1  = lon1 * deg
       th2  = lon2 * deg

       cos_arc = (math.sin(phi1)*math.sin(phi2)*math.cos(th1-th2) + math.cos(phi1)*math.cos(phi2))
       cos_arc = max(-1.0, min(1.0, cos_arc))
       return math.acos(cos_arc) * R
   ```
5. Build a node-coordinate lookup and a distance dictionary consistent with both the MIP and the report format (keep `"depot_start"` and `"depot_end"` as distinct labels but identical coordinates):
   ```python
   coords_by_id = {station_ids[i]: {"latitude": lat[i], "longitude": lon[i]} for i in range(n)}
   coords_by_id["depot_start"] = depot
   coords_by_id["depot_end"]   = depot

   def dist(a, b):
       return great_circle_miles(coords_by_id[a], coords_by_id[b])

   # For MIP (internal indices): dist_idx[(i,j)] where i in {START}∪stations, j in stations∪{END}
   START, END = n, n+1
   def node_to_coord(k):
       if k == START or k == END:
           return depot
       return {"latitude": lat[k], "longitude": lon[k]}

   dist_idx = {}
   for i in [START] + list(range(n)):
       for j in list(range(n)) + [END]:
           if i == j:
               continue
           if i == START and j == END:
               continue  # forbid empty tour when each vehicle must visit ≥1 station
           dist_idx[(i, j)] = great_circle_miles(node_to_coord(i), node_to_coord(j))
   ```
6. Sanity-check the distance logic by listing stations sorted by depot distance (useful for spotting coordinate/order mistakes early):
   ```python
   depot_sorted = sorted(((sid, dist("depot_start", sid)) for sid in station_ids), key=lambda x: x[1])
   print("nearest_to_depot", depot_sorted[:5])
   print("farthest_from_depot", depot_sorted[-5:])
   ```
7. Convert between internal indices and report IDs when writing/reading a route:
   - internal route: `["depot_start", 3, 7, "depot_end"]`
   - report route: `["depot_start", 393, 2008, "depot_end"]`
8. Recompute total travel distance from a candidate `report.json` by summing great-circle distances along each vehicle route (pairwise edges), and validate:
   - each route starts with `"depot_start"` and ends with `"depot_end"`;
   - each non-depot node is a known station ID;
   - no repeated station IDs within the same vehicle route;
   - recomputed travel distance matches `summary.travel_distance_miles` within ~`1e-6`.

## Expected Result
You have all instance parameters, per-station arrays, and distance lookups needed to (a) build the optimizer and (b) independently recompute/verify `travel_distance_miles` from JSON routes.
