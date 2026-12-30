# tripwise
A platform that helps travelers create personalized itineraries in NYC


## Google starting locations for local development

Use a personal Google account to [get a Maps Demo Key](https://developers.google.com/maps/documentation/javascript/demo-key). The demo key has daily request limits.

1. Set `TRIPWISE_GOOGLE_MAPS_KEY` in the environment that starts FastAPI. The backend uses Places API (New) to resolve a selected place ID.
2. Create `frontend/.env.local` with `VITE_GOOGLE_MAPS_KEY=your-demo-key`. Vite exposes this key to the browser for the Google map and address picker. The file is ignored by Git.
3. Restart FastAPI and Vite using the [local setup instructions](IMPLEMENTATION_PLAN.md#step-5-walkthrough). In Trip details, select a suggested NYC hotel, address or landmark. Continue to Places to see the starting pin, then generate an itinerary.
4. Save and reopen the itinerary to use the same starting point. TripWise stores the Google place ID and resolves it again when needed. Live lookups require connectivity and available quota. Trip times and fares still use the local planner.

With no browser key, the local six-hub picker and sample trip are available.
