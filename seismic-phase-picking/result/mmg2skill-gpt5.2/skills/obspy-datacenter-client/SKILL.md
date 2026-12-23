---
name: obspy-datacenter-client
description: Retrieve waveforms and station/event metadata from FDSN-compatible seismic
  data centers using ObsPy’s client APIs.
---

## Steps
1. Initialize an FDSN client: `from obspy.clients.fdsn import Client; client = Client("IRIS")` (or another provider/base URL).
2. Download data as needed:
   - Waveforms: `client.get_waveforms(...)` (returns an ObsPy `Stream`)
   - Events: `client.get_events(...)` (returns a `Catalog`)
   - Stations: `client.get_stations(...)` (returns an `Inventory`).
3. If you do not know the correct data center ahead of time, use a routing client: `from obspy.clients.fdsn import RoutingClient`.

## Expected Result
Waveforms arrive as ObsPy objects (`Stream`/`Inventory`/`Catalog`) that can be processed with ObsPy routines or fed into SeisBench models.
