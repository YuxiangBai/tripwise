# TripWise citywide catalog

**Steps 10A–10E implemented.** The local catalog includes the original nine Midtown records and 91 additions. This is a curated selection of major sights, museums, parks, neighborhoods and visitor experiences. A neighborhood walk counts as one choice. Starting hubs are separate from the 100 visits. Group visits that require one shared ferry ticket.

## Inventory

The borough links are NYC Tourism + Conventions guides for choosing sights. Each record includes a visitor information link. Hours and costs describe a planning snapshot. Confirm ticket availability, seasonal hours and travel connections before visiting.

### [Manhattan](https://business.nyctourism.com/press-media/press-releases/nyc-company-invites-visitors-to-see-manhattan-like-a-new-yorker) and harbor departures · 56

| Area | Visits |
| --- | --- |
| Existing Midtown · 9 | Grand Central Market, Morgan Library & Museum, Bryant Park, NYPL Library Shop, Times Square plazas, St. Patrick’s Cathedral, Paley Museum, Museum of Modern Art, Museum of Arts and Design |
| Midtown · 13 | Empire State Building, SUMMIT One Vanderbilt, Rockefeller Center plaza, Top of the Rock, Radio City Music Hall, Broadway Theatre District walk, Fifth Avenue shopping walk, NYPL main building, Chrysler Building exterior, United Nations Headquarters, Macy’s Herald Square, Madison Square Garden, Intrepid Museum |
| Upper Manhattan · 11 | Central Park highlights walk, Central Park Zoo, The Met Fifth Avenue, American Museum of Natural History, Guggenheim Museum, Frick Collection, Lincoln Center, Apollo Theater, The Met Cloisters, Cathedral of St. John the Divine, Museum of the City of New York |
| West Side and downtown neighborhoods · 12 | High Line, Chelsea Market, Little Island, Whitney Museum, Edge, Vessel, Flatiron Building exterior, Washington Square Park, Greenwich Village walk, SoHo shopping walk, Chinatown food walk, Little Italy walk |
| Lower Manhattan and harbor · 11 | 9/11 Memorial plaza, 9/11 Museum, One World Observatory, Oculus, Wall Street and New York Stock Exchange exterior, Charging Bull, Trinity Church, The Battery, Statue of Liberty and Ellis Island excursion, South Street Seaport, Tenement Museum |

### [Brooklyn](https://business.nyctourism.com/press-media/press-releases/nyc-company-invites-visitors-to-brooklyn-like-a-new-yorker) and the Brooklyn Bridge · 17

| Area | Visits |
| --- | --- |
| Waterfront · 6 | Brooklyn Bridge walk, DUMBO photo walk, Brooklyn Bridge Park, Brooklyn Heights Promenade, Jane’s Carousel, Time Out Market New York |
| Parks and culture · 6 | Prospect Park, Brooklyn Museum, Brooklyn Botanic Garden, Brooklyn Public Library Central Library, Brooklyn Children’s Museum, Green-Wood Cemetery |
| North and south Brooklyn · 5 | Williamsburg walk, Domino Park, Coney Island Boardwalk, Luna Park, New York Aquarium |

### [Queens](https://business.nyctourism.com/press-media/press-releases/queens-where-the-world-comes-to-play) · 12

| Area | Visits |
| --- | --- |
| Western Queens · 5 | MoMA PS1, Gantry Plaza State Park, Museum of the Moving Image, Noguchi Museum, Socrates Sculpture Park |
| Flushing, Corona and the coast · 7 | Flushing Meadows Corona Park and Unisphere, Queens Museum, New York Hall of Science, Citi Field, Queens Botanical Garden, Flushing food walk, Rockaway Beach boardwalk |

### [The Bronx](https://business.nyctourism.com/press-media/press-releases/nyc-company-invites-visitors-to-explore-the-bronx-like-a-new-yorker) · 9

| Area | Visits |
| --- | --- |
| Central and south · 5 | Bronx Zoo, New York Botanical Garden, Arthur Avenue food walk, Yankee Stadium, Bronx Museum of the Arts |
| North and east · 4 | Wave Hill, Van Cortlandt Park, City Island walk, Orchard Beach promenade |

### [Staten Island](https://www.business.nyctourism.com/press-media/press-releases/nyc-company-invites-visitors-to-staten-island-like-a-new-yorker) · 6

| Area | Visits |
| --- | --- |
| Harbor and North Shore · 6 | Staten Island Ferry sightseeing round trip, National Lighthouse Museum, Snug Harbor Cultural Center & Botanical Garden, Alice Austen House, Staten Island Zoo, Fort Wadsworth |

## How to use the citywide catalog

1. Start the app using [the local setup instructions](IMPLEMENTATION_PLAN.md#step-5-walkthrough). Start a new trip on Thursday, January 14, 2027 and choose Grand Central Terminal to reproduce this walkthrough. The sample button deliberately uses the nine-place Midtown fixture.
2. Go to **Places**. Expect 100 records and 84 available that Thursday. Search for “Metropolitan Museum” and star The Met Fifth Avenue. Search for “Queens” to change the visible list and map. Generate the itinerary. The Met stays required even when the search hides it.
3. Select a name to see its visitor notes and source. Searching “Liberty Island” shows the excursion’s departure point at The Battery and how to enable Ferry in Trip details. A browse-only entry cannot be starred, booked or silently included by the planner.
4. Save and reopen the itinerary. Saved trips retain their original catalog, even after a seed update. Editing the inputs and generating a new trip uses the current citywide catalog.

## How data reaches the planner

- [nyc.json](backend/tripwise/nyc.json) is the default seed. [midtown.json](backend/tripwise/midtown.json) is intentionally frozen for the sample trip, historical regression tests, command-line examples and Algorithm Lab. When the API starts using a new seed, SQLite stores a new version. Existing saved trips keep their catalog IDs.
- The [provider interface](backend/tripwise/catalog.py) has two operations. `for_day(on)` includes all places, even those that cannot be scheduled. `load(on)` turns the same date's eligible records into the existing planner inputs. A future external source can populate a new version using the same fields. It must preserve stable IDs and respect the provider’s storage terms.
- [GET /api/places](http://127.0.0.1:8000/api/places?on=2027-01-14) selects the weekday. The places, trips and plans endpoints accept an optional `catalog` of `nyc` (default) or `midtown` (sample). Every preview uses the catalog version attached to the plan.
- Each entry has a unique ID, borough, neighborhood, aliases, approximate access point, estimated visit minutes, visitor notes, source and review date. Hours run Monday through Sunday. A null interval means no scheduled visit that weekday. `hours_kind` distinguishes regular hours, a suggested or conservative seasonal window, and unknown hours. There is no live availability or holiday calendar.
- `price_kind` distinguishes standard adult admission, free entry, starting prices, suggested prices, estimates and unknown prices. Fees, discounts and spending on meals or purchases are generally excluded. `weekday_cents` overrides the base price by weekday, with Monday numbered 0. A starting price may underestimate actual ticket cost. An unknown price remains null and cannot enter the optimizer.
- **With Ferry off, 16 browse-only entries** include seven ferry-dependent outings, seven scheduled tours or seasonal venues, one appointment-dependent museum and Brooklyn Museum pending direct price and hours verification. Their catalog links are for further research. This is a data review date, not a guarantee of opening or availability.
- To keep the expanded catalog usable, [the day planner](backend/tripwise/local_search.py) initially considers up to 10 candidates, preserving required visits. Optional places are ranked near the day's commitments or starting point with four minutes of preference per interest star. The cap can miss a better combination. It does not restrict what travelers can browse or star. Step 10C adds a second search around the resulting itinerary. Citywide travel uses the crossing and station rules below.

## Step 10B walkthrough

In Trip details, select **Walking** and **Ferry**. On January 14, 2027, star **Statue of Liberty and Ellis Island**. TripWise routes the approach to The Battery and reserves a five-hour sightseeing block including security, both islands and the return to Manhattan. The $26 planning price covers the ferry once. The estimated window runs from 09:00 to 16:30. Check the operating calendar and ticket slot with the operator. [National Park Service visitor hours](https://www.nps.gov/stli/planyourvisit/hours.htm) and [fees](https://www.nps.gov/stli/planyourvisit/fees.htm).

Try **National Lighthouse Museum** as the must-see. Each water crossing between Whitehall and St. George uses a free 25-minute ride, a 30-minute boarding allowance and walking access at both ends. Trips can finish on Staten Island. A later mainland stop incurs a return crossing. The standalone ferry sightseeing visit reserves its own 90-minute round trip and is mutually exclusive with a through crossing that day. [NYC DOT ferry schedule](https://www.nyc.gov/html/dot/html/ferrybus/siferryschedule.shtml).

The local [transport model](backend/tripwise/transport.py) sums estimated street approaches and selected bridge lengths and chooses the shortest modeled crossing path for each mode. One-way road restrictions apply to the Harlem River bridges. Citywide subway estimates use the bundled MTA regular GTFS network, with directed stopping patterns, up to two transfers and up to 1.5 km of estimated walking at each end. Same-area distances, taxi prices, and train times are estimates. The map connects stops in visit order. [Brooklyn Bridge](https://www.nyc.gov/html/dot/html/infrastructure/brooklyn-bridge.shtml), [Harlem River bridges](https://www.nyc.gov/html/dot/html/infrastructure/bridges-harlem.shtml) and [MTA subway map](https://www.mta.info/map/5341).

## Step 10C · Measuring the shortlist

The interactive planner first builds the existing ten-candidate plan. For the second pass it keeps every visit in that plan and ranks the remaining, previously untested places by estimated score per minute. That estimate uses the traveler’s style, the admission and fare, and travel from the origin or a stop already in the route. The top four join a local search that can insert or replace visits. Every accepted move must satisfy the full day constraints and strictly improve the score. This also runs during day regeneration and the rebuild stage after a delay.

Run `python3 -m examples.shortlist` from the backend folder to compare the original shortlist, four or eight extra candidates, and unrestricted greedy plus local search. The table gives the median score and elapsed solver time over three runs per policy on one machine. All policies share one prepared catalog for Thursday, January 14, 2027. Timings exclude catalog preparation, HTTP and rendering.

| Scenario | First ten | Four extra | Eight extra | Unrestricted |
| --- | --- | --- | --- | --- |
| 12-place morning | 10.325 / 19 ms | 10.325 / 20 ms | 10.325 / 21 ms | 10.325 / 23 ms |
| 12-place booking | 3.8515 / 9 ms | 3.8515 / 9 ms | 3.8515 / 9 ms | 3.8515 / 9 ms |
| City lunch break | 9.76 / 28 ms | 9.76 / 34 ms | 9.76 / 45 ms | 9.76 / 945 ms |
| City afternoon | 8.928 / 81 ms | 10.9635 / 191 ms | 10.9635 / 378 ms | 10.9635 / 10,269 ms |
| City full day | 26.197 / 981 ms | 26.197 / 1,343 ms | 26.197 / 1,339 ms | Unmeasured |

Branch and bound independently proved the two 12-place optima with a three-visit limit. Citywide scores compare heuristics on 84 eligible places. Four extras achieved the same median scores as eight here at lower afternoon latency. A 350 ms allowance applies to the second local search only and is checked between route evaluations. Individual evaluations can overrun the allowance. Timing can affect which improving moves finish. The full-day case illustrates the cost of widening when the original score holds.

## Step 10D · Browsing the catalog

In Choose your stops, combine search with borough, category and free-entry filters. The list and map show the same matches. A commitment outside those results has a Show in list button that clears the filters and opens its details. Browsing leaves the itinerary preferences intact.

## Step 10E · Rollout verification

The backend suite passed all 103 tests, including the Midtown sample, reopening a trip with its original catalog, and a five-day walking trip with a fixed booking. The five-day regression checks visit hours, date-specific admission, unique stops and the shared budget against the returned itinerary.

One local API run produced one-, three- and five-day city trips in 0.68, 0.47 and 0.90 seconds respectively, using a January 14 start, a $120 trip budget and the Met as the first day’s must-see. These single-run timings include API handling in the test client. In Algorithm Lab, the exact solvers proved scores of 8 for the puzzle and 11.206 for Midtown. Both reached the 1.5-second limit for the full-day scenario, leaving its optimum unknown.

The production frontend built successfully. In headless Chrome at 390 × 844, Brooklyn plus free entry showed 11 attractions and 12 map pins including Grand Central. Clicking a pin opened its matching row. Revealing a hidden must-see cleared the filters and focused its row. The page fit the viewport without horizontal scrolling.

## Updating the local data

Edit the city seed, check the operator’s visitor page, record the review date and leave the ID unchanged. Use `browse_only` with an explanatory note for a visit that cannot be scheduled reliably. Restart FastAPI to register the updated snapshot. From `backend`, run `python3 -m unittest tests.test_city_catalog -v` for the citywide checks or `python3 -m unittest -q` for the full suite.

## Implementation order

1. **Build the citywide catalog.** Preserve the nine IDs and the Midtown data used in Algorithm Lab. Keep the current eight interest categories. Record borough, neighborhood, aliases, entry coordinates, suggested duration, regular hours, standard adult admission, ticket conditions, source URL and review date per place. Distinguish a suggested walking window from venue hours and a price estimate from a fixed price. Display variable or unverified information explicitly. Never interpret an unknown ticket price as free. Keep event-only or unverified entries visible for research but out of automatic planning until the visit can be modeled.
2. **Handle geographic constraints.** Use actual access points. For walks with distinct endpoints, store both or define a clearly labeled out-and-back route. Keep walking, subway and taxi preferences. Require explicit ferry consent for ferry-dependent visits. Use the [National Park Service guidance](https://www.nps.gov/stli/planyourvisit/basicinfo.htm) for a ticketed round trip from The Battery, including security, travel and return time. Model the [free Staten Island Ferry](https://www.nyc.gov/html/dot/html/ferrybus/sif-traveler-info.shtml) separately. Account for a crossing only once if the user continues sightseeing on Staten Island. Do not invent direct subway links across water. Keep travel times labeled as estimates.
3. **Keep planning responsive.** Compare the unrestricted planner with a shortlist of optional stops ranked by interests, affordability, travel time and proximity to commitments. Always retain must-sees and reservations. Expand the shortlist if the day has unused capacity. Apply the same rules to regeneration and delay replanning. Measure the speed and score trade-off on fixed examples before choosing a shortlist size.
4. **Make the catalog easy to browse.** Add name and alias search, borough and category filters, and a free-entry filter shared by the list and map. Keep starred and booked places accessible when filters change. Browsing filters should not silently exclude attractions from the itinerary. Update Midtown-only text where it describes the entire city.
5. **Verify the rollout.** Test geographic coverage, unique IDs, sources, hours, prices and valid coordinates. Check that citywide trips honor travel modes, tickets, budgets, closing times and commitments. Reopen an old trip using its saved catalog. Check one-, three- and five-day plans, timing, map use on a phone, the original sample and all three Algorithm Lab benchmarks.

## Baseline for the performance check

A single local six-hour test used a $120 budget, Balanced scoring and all three existing travel modes. Extra places were synthetic copies of the nine current records with shifted coordinates. The 9-, 40- and 100-place runs took approximately 0.07, 3.69 and 5.59 seconds. Only the local search phase had a two-second limit. The two larger runs reached it. These figures motivate a test with the real expanded data and do not predict real citywide performance.
