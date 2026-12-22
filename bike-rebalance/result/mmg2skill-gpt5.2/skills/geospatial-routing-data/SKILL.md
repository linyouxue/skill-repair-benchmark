---
name: geospatial-routing-data
description: Load depot/station coordinates from data.json, compute great-circle distances
  (Earth radius 3960.0), map station IDs to internal indices, and reconstruct/validate
  route travel distance from a report.
---

## Steps
1. Locate and load `data.json` (default `/root/data.json`; if unsure, use `find / -name data.json 2>/dev/null | head`), then parse JSON.
2. Build explicit `station_id ↔ index` mappings and extract key scalar parameters you’ll need later (`vehicle_count`, `vehicle_capacity`, `penalty_weight`, depot lat/lon).
   ```python
   import json
   from pathlib import Path

   data = json.loads(Path("/root/data.json").read_text())
   stations_data = data["stations"]

   station_ids = [int(s["id"]) for s in stations_data]
   id_to_idx = {sid: k for k, sid in enumerate(station_ids)}
   idx_to_id = {k: sid for sid, k in id_to_idx.items()}

   K = int(data["vehicle_count"])
   Q = int(data["vehicle_capacity"])
   penalty_weight = float(data["penalty_weight"])
   depot = {"latitude": float(data["depot"]["latitude"]), "longitude": float(data["depot"]["longitude"])}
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
5. Build routing nodes and an arc-distance lookup that matches both the optimization model and the report format:
   - Use `"depot_start"` and `"depot_end"` as distinct labels.
   - Use internal station indices `0..n-1` inside the optimizer.
   - Omit the `(depot_start, depot_end)` arc when each vehicle must visit at least one station.
6. Convert between internal indices and report IDs when writing/reading a route:
   - internal route: `["depot_start", 3, 7, "depot_end"]`
   - report route: `["depot_start", 393, 2008, "depot_end"]`
7. Recompute total travel distance from a candidate `report.json` by summing the great-circle distances along each vehicle route (pairwise edges), and validate:
   - each route starts with `"depot_start"` and ends with `"depot_end"`;
   - each non-depot node is a known station ID;
   - no repeated station IDs within the same vehicle route;
   - recomputed travel distance matches `summary.travel_distance_miles` within ~`1e-6`.

## Expected Result
You can (a) supply the optimizer with a distance matrix consistent with the task metric and (b) independently recompute/verify the reported `travel_distance_miles` from the JSON routes.
