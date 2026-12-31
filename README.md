# tripwise
A platform that helps travelers create personalized itineraries in NYC


## Google starting locations for local development

Use a personal Google account to [get a Maps Demo Key](https://developers.google.com/maps/documentation/javascript/demo-key). The demo key has daily request limits.

1. Create `frontend/.env.local` with `VITE_GOOGLE_MAPS_KEY=your-demo-key`. Vite uses it for the map and address picker. Git ignores this file.
2. From `backend`, run `python3 -m tripwise.dev`. This local launcher uses the same demo key for Places and Routes. An explicitly configured `TRIPWISE_GOOGLE_MAPS_KEY` takes precedence. When starting FastAPI directly with Uvicorn, set that server variable yourself.
3. Restart FastAPI and Vite using the [local setup instructions](IMPLEMENTATION_PLAN.md#step-5-walkthrough). In Trip details, select a suggested NYC hotel, address or landmark. Continue to Places to see the starting pin, then generate an itinerary.
4. Save and reopen the itinerary to use the same starting point. TripWise stores the Google place ID and resolves it again when needed. Trip days share an in-progress lookup for the same place. The server reuses a verified location for up to 15 minutes. When a fresh location lookup is unavailable, saved trips can still open with their recorded stops and times. Choose built-in locations in Edit trip to recalculate during the outage. On citywide trips, Google Routes can check walking and taxi legs leading up to fixed reservations. Subway checks use the bundled MTA timetable locally. Each new generation or preview uses at most 12 route requests across its days. The itinerary labels local fallback estimates and Google Routes durations. Ferry timing and fares remain local estimates.

In Trip details, choose **Choose a built-in starting point** to use any catalog attraction or one of the six transit hubs without a Google address lookup. This option is available even if Google search fails. Without a browser key, the built-in picker appears directly. During a Places outage, a custom reservation can be switched to a catalog venue while keeping its time window. On mobile, the itinerary loads its map when you first open it and reuses it when you return to the timeline and reopen it. After Google returns HTTP 429, the backend pauses requests to the affected service for the supplied retry interval, or five minutes by default. If the Google map fails to load, the map panel shows the starting point and stop list.


## Working trip recovery

TripWise restores the current draft, planning step, selected day, and applied itinerary changes in the same browser. **Save trip** creates or updates a named entry in **My trips**. The local server retains its latest 128 working plan versions in SQLite so recent recovered schedules can still be edited and saved after a server restart. The browser keeps a readable itinerary if its server version expires.


## Offline subway routing

Citywide itineraries use the bundled [MTA regular subway GTFS feed](https://www.mta.info/developers) and [MTA station directory](https://data.ny.gov/Transportation/MTA-Subway-Stations/39hk-dx4f/about_data). The bundled feed covers November 1, 2026 through May 15, 2027. The planner applies its weekday calendars and holiday exceptions. Outside those dates it extrapolates the normal weekday or weekend pattern.

The importer groups daytime trips departing their terminals from 06:00 to 21:59 by service, route and ordered station sequence. It summarizes scheduled running times and uses half the median interval between departures of each pattern as its wait estimate (30 minutes for a single run). The planner compares direct rides and journeys with up to two transfers, respecting direction, GTFS station transfer links and their minimum connection times. Station access and exit walks are estimated within the same land area, up to 1.5 km at either end. These initial estimates represent typical daytime service. For subway journeys leading up to a fixed reservation on a covered date, the planner checks published train departures and arrivals using the actual planned departure minute, estimated access and exit walks, and the minimum time to change trains. It includes trains continuing past midnight from the previous service date. The itinerary identifies timetable checks and shows station times. Check the MTA for disruptions and real-time service. Fares use TripWise’s existing budget estimate.

To refresh the bundled dataset, run these commands from the project root. The importer writes both the compact network JSON and the compressed timetable. Keep both bundled files from the same feed version.

```sh
curl -fL https://rrgtfsfeeds.s3.amazonaws.com/gtfs_subway.zip -o /tmp/mta-subway.zip
curl -fL 'https://data.ny.gov/resource/39hk-dx4f.csv?$limit=1000' -o /tmp/mta-stations.csv
python3 backend/tools/import_subway.py /tmp/mta-subway.zip /tmp/mta-stations.csv
```
