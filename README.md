# tripwise
A platform that helps travelers create personalized itineraries in NYC


## Google starting locations for local development

Use a personal Google account to [get a Maps Demo Key](https://developers.google.com/maps/documentation/javascript/demo-key). The demo key has daily request limits.

1. Create `frontend/.env.local` with `VITE_GOOGLE_MAPS_KEY=your-demo-key`. Vite uses it for the map and address picker. Git ignores this file.
2. From `backend`, run `python3 -m tripwise.dev`. This local launcher uses the same demo key for Places and Routes. An explicitly configured `TRIPWISE_GOOGLE_MAPS_KEY` takes precedence. When starting FastAPI directly with Uvicorn, set that server variable yourself.
3. Restart FastAPI and Vite using the [local setup instructions](IMPLEMENTATION_PLAN.md#step-5-walkthrough). In Trip details, select a suggested NYC hotel, address or landmark. Continue to Places to see the starting pin, then generate an itinerary.
4. Save and reopen the itinerary to use the same starting point. TripWise stores the Google place ID and resolves it again when needed. Trip days share an in-progress lookup for the same place. The server reuses a verified location for up to 15 minutes. When a fresh location lookup is unavailable, saved trips can still open with their recorded stops and times. Choose built-in locations in Edit trip to recalculate during the outage. On citywide trips, Google Routes checks the actual walking, subway, and taxi legs leading up to fixed reservations. Each new generation or preview uses at most 12 route requests across its days. The itinerary labels local fallback estimates and Google Routes durations. Ferry timing and fares remain local estimates.

In Trip details, choose **Choose a built-in starting point** to use any catalog attraction or one of the six transit hubs without a Google address lookup. This option is available even if Google search fails. Without a browser key, the built-in picker appears directly. During a Places outage, a custom reservation can be switched to a catalog venue while keeping its time window. On mobile, the itinerary loads its map when you first open it and reuses it when you return to the timeline and reopen it. After Google returns HTTP 429, the backend pauses requests to the affected service for the supplied retry interval, or five minutes by default. If the Google map fails to load, the map panel shows the starting point and stop list.
