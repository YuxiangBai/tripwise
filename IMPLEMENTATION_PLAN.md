# TripWise — implementation plan

**Review status.** We’ve agreed on all six decisions. At each build step we’ll first predict what should happen with a small example, then implement it, run a test, and explain the result and the trade-off.

## What we’re building

TripWise is a personalized NYC itinerary optimizer that one traveler can use and demonstrate alone. It answers two questions.

1. Given my interests, time and total budget, which places should I visit each day and in what order?
2. When something changes, how much of my trip can I still keep?

The second question is the centerpiece of the demo. Python is the preferred language.

## Decision 1 — agreed scope

Target **1–5 days in NYC**, subject to having enough suitable attractions. Build and test a single-day optimizer first. A trip planner will call it once per date, carrying forward the remaining budget and tracking which places have already been scheduled. A one-day trip uses the same path.

The trip planner will account for date-specific opening hours, avoid repeat visits and protect future commitments. The day optimizer only needs the places, time, budget and commitments available for its date. Planning sequentially keeps each day easy to test, though an early choice can leave fewer good options for later days. We won’t claim the best possible plan across all days.

**Example acceptance test.** For a three-day trip with $450, Day 1 uses $140 and Day 3 has a required $60 booking. That leaves $250 for optional visits across Days 2 and 3. An attraction scheduled on Day 1 must be absent from Days 2 and 3. If the only remaining attraction is closed on Day 2, show free time.

**Later extension.** If a delay displaces a flexible stop, offer to move it to a later day only if it fits that date’s hours, budget and reservations. Keep completed visits unchanged.

## A demo we can test by hand

Imagine starting at Grand Central at 9 AM with $120, finishing by 6 PM and keeping a 3 PM reservation. Choose museums as a favorite and mark one place as a must-see. Show the route, visits, travel modes, waiting and total cost. Now finish lunch 45 minutes late.

For this example, enable walking only. Each walk takes 10 minutes, whether going directly from lunch to the reservation or walking either leg via the gallery. The times are illustrative.

| Event | Original plan | After the delay |
| --- | --- | --- |
| Finish lunch | 1:00 PM | 1:45 PM |
| Optional 60-minute gallery visit | 1:10–2:10 PM | Removed |
| Reach the reservation | 2:20 PM | 1:55 PM if going directly |
| Fixed reservation | 3:00 PM | 3:00 PM |

Keeping the gallery would mean arriving at 3:05 PM. TripWise should explain the five-minute conflict, preserve the completed morning and its costs, and check whether a shorter stop fits. If the **gallery itself** were mandatory, the traveler would need to change a commitment. The app should explain that conflict.

## Decision 2 — agreed technology stack

**Vue.js** will handle the traveler’s inputs, selected day, map and timeline. Switching between days should display the existing plan immediately. Only changes that affect the itinerary need a new planning request.

**FastAPI** will validate requests from Vue, call the Python planner and return JSON. Keep scheduling, budget checks and scoring in ordinary Python functions so we can test them independently of the browser and API.

For example, when the traveler reports a 45-minute delay, Vue sends the current plan, completed stops and updated time. Python checks what still fits and returns the revised schedule and reasons for changes. Vue displays both versions so the traveler can compare them.

## Decision 3 — saved trips and transportation

- **Attractions.** Begin with 8–12 Midtown places for a walking demo from Grand Central. Expand toward 30–40 places across NYC for multi-day tests. Give each place a stable ID, name, coordinates, category, estimated visit duration, price and weekly opening hours. Track the source and date checked for prices and hours. Label sample values and estimates.
- **Saved trips.** Use SQLite behind FastAPI. Travelers can name, save, reopen and edit trips. Preserve dates, preferences, budget, reservations, ordered stops, travel modes, estimated times and costs, completed visits and actual spending. Opening a saved plan should restore it without triggering a new optimization.
- **Travel modes.** Support walking, subway and taxi. Count door-to-door travel time and transportation costs in the same schedule and budget as visits. Show the chosen mode, time and cost for each leg.

### Proposed first implementation

Keep the demo local to one traveler, with no account setup. Store the attraction catalog in SQLite and save each trip as a snapshot that includes the estimates used when planning. A replan can be previewed before the traveler saves changes. A shared deployment would need a way to keep different travelers’ saved trips private.

Let travelers choose which modes to allow. For each ordered pair of places, store a separate time and cost estimate for each available mode. Include access walks, waiting and transfers in the subway estimate, and pickup time in the taxi estimate. Start with clearly labeled sample estimates and fixed test cases. Leave unavailable options out. Live fares, traffic and train departures are outside the initial proposal.

**Transport acceptance test.** With 20 minutes to a reservation and $10 available for this leg, use these illustrative estimates.

| Mode | Door-to-door time | Cost | Outcome |
| --- | ---: | ---: | --- |
| Walk | 30 min | $0 | Arrives 10 minutes late |
| Subway | 18 min | $3 | Arrives 2 minutes early and leaves $7 |
| Taxi | 12 min | $22 | Exceeds the available budget by $12 |

The planner should select the subway. If the traveler disables it, explain the conflict. With a 12-minute deadline and $22 available, the taxi should fit exactly.

## Decision 4 — five travel styles

Interests describe what the traveler enjoys. The selected style describes how they want to spend their day. Save both with the trip. Every style must respect the same hard constraints, including the budget, opening hours, allowed modes and fixed commitments.

| Style | What it favors |
| --- | --- |
| Explorer | More visits that match the traveler’s interests |
| Budget Traveler | Lower admission and transportation costs |
| Relaxed Traveler | Less walking and more breathing room between commitments |
| Time Efficient | Less time spent traveling and waiting |
| Balanced | A mix of personal interest, cost, travel time and walking effort |

**Scoring progression.** Start by adding the interest ratings for optional visits. Then compare feasible routes using weighted scores for each style. Use the same reference scales across candidate routes so dollars, minutes and distance are comparable. Test the weights before settling on them. Check that a penalty for cost or travel doesn’t make an empty day the preferred outcome when worthwhile visits fit.

**Style acceptance test.** Hold the traveler, destination and schedule fixed. Suppose a $3 subway ride takes 25 minutes and a $20 taxi takes 12 minutes. Both fit the budget and there is no waiting at the destination. Budget Traveler should favor saving $17, while Time Efficient should favor saving 13 minutes. With only $10 available, both must select the subway. These are sample inputs. Styles can return the same plan when there’s no meaningful trade-off.

## Decision 5 — optimization and replanning

Use greedy insertion followed by local search for interactive planning. Use exact search on small cases to measure how much quality we give up for speed. Keep the same feasibility checks and scoring rules across algorithms.

This is a version of the **orienteering problem with time windows**. We choose a subset of places as well as their order. Opening hours, the day deadline, budget, exclusions and required stops are hard constraints. Preferences rank routes that satisfy them.

Keep one shared function for evaluating a proposed order. Starting at the current location and time, try the allowed modes for each leg. Add travel time and fare, wait if the venue opens later, then add the visit duration and cost. Keep both faster and cheaper alternatives when either could help with later stops. Reject duplicate visits, overspending, late arrivals at reservations and visits that finish after closing or the day deadline. Return a timeline and totals, or a specific reason the order fails.

The baseline will try the required stops in both orders when applicable. For each feasible starting order, try inserting each optional stop in every gap. Keep the feasible insertion that adds the most preference points per additional minute, using at least one minute in the denominator because a visit can absorb existing waiting time. Repeat until nothing useful fits. Once styles are enabled, use the gain in the chosen style’s score to rank insertions. This greedy rule is fast to explain and can miss a better combination.

**Local search.** Try moving or swapping stops, reversing a section of the route (2-opt), or replacing an optional stop with one or two others. Evaluate each change as a unit, including travel and waiting. Accept only feasible changes that improve the chosen style’s score. Stop when no tested change helps or the search reaches its time limit. This can improve a route without guaranteeing a global optimum.

**Replanning.** Freeze completed visits, update the time, location and spending, and preserve future reservations. Replay the remaining stops in order. If they still fit after a delay, keep them. Otherwise compare two candidates. One repairs the old route by removing optional stops until it fits and filling any gaps. The other rebuilds from the remaining commitments with greedy insertion and local search. Favor fewer changes when scores are close. Start with exact ties and test a wider tolerance later. Show a specific conflict only when the evaluator can demonstrate it.

**Multi-day budget proposal.** Reserve the cost of required stops and necessary transportation, then divide the uncommitted budget across remaining days and carry savings forward. An even split can underfund a day with many paid attractions. Compare with more flexible allocation later.

For small cases, enumerate possible visit sequences, including routes that stop early. This gives us a reference answer for checking the greedy result. Suppose we have 60 minutes and no travel. A 35-minute stop worth 5 points has a slightly higher rate (5/35) than either of two 30-minute stops worth 4 points each (4/30). Greedy earns 5. Taking both shorter stops earns 8. This is our first benchmark.

**Exact search and benchmarks.** First use backtracking to explore all feasible orders and travel choices on tiny cases. Then add branch and bound. Skip a branch only when it cannot be completed feasibly or a valid upper bound shows it cannot improve the best score. Verify that pruning preserves the exhaustive result. Show an optimality gap only when exact search has proved the optimum and the denominator is positive. Label incomplete searches clearly.

## Decision 6 — screens and user journey

Use a light travel theme with warm neutrals, deep teal accents and NYC photography. Give the itinerary and Algorithm Lab compact layouts with clear numbers and labels. Use four pages, with replanning inside the itinerary.

1. **Plan a trip.** Open directly on a short setup form, with an optional example trip. Collect dates, daily hours, starting point, budget and allowed modes. Then pick interests and a travel style. Browse attractions on a map or in a list. Start with one flexible must-see and one fixed reservation per day. Explain conflicting requirements beside the relevant controls.
2. **Itinerary.** Show trip totals and day tabs above a timeline and numbered map. Selecting a stop highlights it in both views. Show times, fares and travel modes between stops. On a phone, let the traveler switch between timeline and map. Keep the timeline usable if map tiles fail.
3. **Replan within the itinerary.** Mark stops complete and report a delay. Preview the original and revised schedule together, with an explanation of each change. Apply or discard the proposal. Saving is explicit so a preview cannot overwrite a saved trip.
4. **My trips.** List saved trips by name and dates. Reopen a trip at its saved progress, edit it and save again.
5. **Algorithm Lab.** Include a secondary navigation link visible to everyone. Run the same small example through each solver. Show the route, score, runtime, travel time, cost and optimality gap when available. No traveler needs to visit the lab to plan a trip.

## Build sequence

**Steps 1–9 and 10A–10E complete.** See the [citywide catalog walkthrough](NYC_CATALOG_PLAN.md#how-to-use-the-citywide-catalog) for the 100-place planner. Earlier steps describe the original nine-place demo. [Start the app](#step-5-walkthrough) and try the [three-day walkthrough](#step-6-walkthrough) or the [Algorithm Lab](#step-9-walkthrough). Install the backend requirements below before running the full test suite.

The first example calculates arrival times by hand. The second uses the shared route evaluator. The third chooses stops and transportation for a sample Thursday in Midtown. Add `--compare` to show what local search changes. The fourth previews changes after lunch. Run these commands from the project root.

```sh
cd backend
python3 -m examples.lunch_delay
python3 -m examples.check_route
python3 -m examples.plan_day --style baseline
python3 -m examples.plan_day --style balanced
python3 -m examples.plan_day --style all
python3 -m examples.plan_day --style budget --compare
python3 -m examples.plan_day --style all --compare
python3 -m examples.replan --delay 40
python3 -m examples.replan --delay 45
python3 -m examples.replan --delay 45 --short-stop
python3 -m examples.replan --delay 45 --mandatory
python3 -m unittest -v
```

**How Step 2 works.** For a fixed order of places, the checker keeps a table of possible departure times after each stop. When two schedules reach the same stop and finish at the same time, the cheaper one can afford every remaining option that the other can. This works with fixed travel times, independent fares and free waiting. Different finish times stay in the table because an earlier arrival can protect a later reservation.

**How Step 3 changes the checker.** Without a style the checker still minimizes spending and then finish time. With a style, two schedules finishing the same stop at the same minute can differ in cost and comfort. Sort them by cost. Keep a more expensive schedule only when its accumulated penalty is lower than every cheaper alternative. A later admission fee may make the cheaper route the only one the traveler can afford. This rule relies on additive penalties and the same future options for both routes.

### Step 3 walkthrough

1. [Load the catalog](backend/tripwise/catalog.py) for the chosen weekday and precompute travel options. The [nine Midtown places](backend/tripwise/midtown.json) have stable IDs. Regular hours run Monday through Sunday. A null entry means closed. The dataset records source links and the check date. Approximate coordinates, visit durations, suggested sightseeing windows and transportation estimates are demo inputs. Ticket prices use standard adult admission without discounts or fees. Purchases, holidays and exceptional closures are outside this fixture.
2. [Seed the route](backend/tripwise/greedy.py) with the must-see and the reservation, trying both orders. For each feasible seed, test every remaining rated attraction in every gap. Each trial runs the full checker. A booking stays fixed even when a new stop fills time before it.
3. [Score the trial](backend/tripwise/scoring.py). One optional interest star is 10,000 integer units. Subtract penalties for spending, travel and waiting, walking effort and, for Relaxed, arriving fewer than 15 minutes before the booking. Weights are illustrative. Compare scores only within the same style. For the interest-only baseline use `style=None`.
4. Compare score gain divided by the extra minutes until the final stop ends. Use one minute as the minimum denominator. For example, filling a 40-minute wait with a nearby 20-minute visit can add zero minutes to the day's finish time. The trace prints each insertion position at the time of the decision. Later insertions can shift that position.
5. Keep the best insertion and repeat. If all gains are nonpositive, stop. For a completely empty day, offer the highest-gain feasible rated first stop even if its penalty exceeds its rating. Choose the better finished plan across seed orders. This is a heuristic. Our 60-minute test deliberately produces 5 points where two shorter visits would earn 8.

Travel estimates use straight-line distance with a street detour allowance. Subway and taxi options use illustrative distance thresholds, fares and speeds. These estimates do not establish that a particular subway connection exists. The local JSON file seeds a versioned catalog in SQLite.

### Step 3a walkthrough

1. [Local search](backend/tripwise/local_search.py) starts with the greedy plan. Each pass tries swaps, relocations, segment reversals (2-opt), insertions and optional-stop replacements. Replacing one stop with two adjacent stops is a single edit. In the 60-minute example, either shorter visit alone scores 4, so the search needs to evaluate the pair together to improve from 5 to 8.
2. Recompute travel choices, timing, waiting and cost for every distinct proposed order. A shortcut between two stops could cause an earlier arrival and a longer wait. A reversal might require different routes in the opposite direction. Checking the entire schedule catches both effects.
3. Keep the best strict score improvement per pass. A previously tested order always gets the same score for the same request. Since the accepted score only increases, we can skip repeated orders. The result keeps the original greedy plan and a trace of accepted edits.
4. Stop when no edit helps. An optional time limit in seconds stops the search between evaluations and returns the best complete result so far. The limit excludes greedy construction. Neither stopping condition guarantees a global optimum.

For the Budget demo, swapping Bryant Park and St. Patrick’s Cathedral cuts estimated walking from 94 to 75 minutes and preserves all eight stops, the $75 total and the 3 PM MoMA booking. The Balanced demo finds no improvement. Compare scores within each style because each uses different weights.

### Step 4 walkthrough

[Replanning after a delay](backend/tripwise/replan.py) assumes a valid original schedule and a traveler still at the last completed stop. The delay is measured from that stop’s scheduled finish. The original schedule stays available for comparison. The preview records the actual departure minute separately from the completed visits.

1. Keep the completed visits and exclude their IDs from future plans. Subtract actual spending to date, or use the prior trip total minus pending fares and admissions. This preserves earlier spending corrections and avoids charging for a completed ride twice.
2. **Unchanged** means no time or spending changed. **Replay** means the old stop order still works after updating times and evaluating transportation again.
3. When replay fails, **repair** tries dropping one optional stop at a time, keeping the order of surviving stops and filling gaps. If no single deletion works, it drops the lowest-rated optional stop and tries again. **Rebuild** runs greedy insertion and local search on the remaining day. Compare feasible candidates by score, then retained stops and fewer additions. Prefer repair on a full tie.
4. A preview includes the old and proposed schedules, differences by place ID and the conflict that prevented replay. If the commitments cannot be scheduled, return a conflict and leave the original intact. The search is heuristic, so a failed search is not a general proof of impossibility.

In the [lunch demo](backend/examples/replan.py), the gallery closes at 3 PM and the reserved tour runs from 3 to 4 PM. Leaving lunch 40 minutes late uses exactly the available slack. At 45 minutes late, keeping the gallery would miss the tour by five minutes. The preview drops the gallery or suggests a short garden visit if available. Requiring both the gallery and the booked tour produces a conflict.

### Step 5 walkthrough

Use two terminals from the project root. We tested with Python 3.12 and Node 24. In the first terminal, set up the Python environment and start FastAPI.

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m unittest -q
python3 -m uvicorn tripwise.api:app --host 127.0.0.1 --port 8000
```

In the second terminal, install the frontend packages and start Vite. Use `npm run build` to check the production build separately.

```sh
cd frontend
npm ci
npm run dev
```

Open [TripWise](http://127.0.0.1:5173/) and select **Try sample trip**. The sample Thursday starts at Grand Central Terminal and includes Bryant Park and a 3 PM MoMA reservation. Use the clock beside Grand Central Market, the second stop. Preview 45 extra minutes. The estimate should change from $98 for eight stops to $78 for seven. The first two visits and MoMA booking stay fixed. **Keep original** discards the preview. **Apply changes** updates the timeline and map. **Reset day** restores the first plan and clears completed visits and spending updates.

**How the pieces work together**

1. [Trip setup](frontend/src/Planner.vue) collects the date, hours, daily budget, transportation, interests and required visits. [Pinia](frontend/src/trip.js) keeps the draft separate from the current itinerary. Vite forwards requests under `/api` to FastAPI.
2. [FastAPI](backend/tripwise/api.py) serves the nine Midtown demo places at `GET /api/places?on=2027-01-14&catalog=midtown`. Omit the catalog parameter for the expanded NYC catalog. The original one-day endpoint validates `POST /api/plans` and calls the same optimizer as the Python example. A 422 response signals invalid inputs. A 409 explains a planning conflict. Explore the request fields in the [interactive API docs](http://127.0.0.1:8000/docs).
3. [The itinerary](frontend/src/Itinerary.vue) renders the stops, costs and travel times returned by Python. The [map](frontend/src/RouteMap.vue) connects stops in visit order. Its lines are schematic. Fares and travel times are estimates. The timeline works even if OpenStreetMap images fail to load.
4. In the original one-day API, a delay sends the plan ID and progress to `POST /api/plans/{plan_id}/replan`. For the demo the body is `{"completed": 2, "delay_minutes": 45, "spent_cents": null}`. A null amount uses estimated spending or the last spending correction plus subsequent costs. The server returns a separate plan ID for the preview. Only applying the preview changes the plan the browser uses.

The API keeps the last 128 working plans and previews in one server process. Restarting clears these temporary IDs. [Saved trips](#step-8-walkthrough) survive a restart and receive fresh working IDs when opened.

### Step 6 walkthrough

The numeric examples below use the original Midtown dataset. Since Step 10A, new trips in the UI use all five boroughs and may choose different stops. Use `catalog="midtown"` in the trip request to repeat the original fixture through the API.

In [TripWise](http://127.0.0.1:5173/), keep January 14, 2027, the default hours, $120 and all three transportation modes. Choose **3 days** and leave the interest ratings and Balanced style unchanged. Star Bryant Park on Day 1 and reserve the Museum of Modern Art at 3 PM on Day 3. Generate the itinerary.

- The three dates should have nine distinct stops in total. The trip estimate is $98, leaving $22 unallocated.
- On Day 1, click the clock beside Grand Central Market. Preview a 45-minute delay and $7.50 spent today. The estimated trip cost rises to $105.50. After applying the change, Day 3 still has the 3 PM reservation. **Reset trip** restores all three original days.
- [The trip tests](backend/tests/test_trip.py) reproduce this demo. Run `python3 -m unittest tests.test_trip -v` from the backend directory with the virtual environment active.

**How the planner works**

1. [The trip planner](backend/tripwise/trip.py) loads the regular opening hours for each weekday. Before scheduling optional stops, it prices the cheapest feasible order and transportation for each date’s required visits. It protects those IDs and costs across the trip.
2. For each date, subtract all remaining commitments from the remaining money, then divide the difference by the number of days left. Add today's required costs to today's share. After planning, deduct only the actual estimate for this date. Unused dollars and leftover cents carry forward.
3. In the $450 test, Day 1 costs $140 and Day 3 needs $50 for admission plus $10 for transportation. That leaves $250 for optional visits. Day 2 has a $125 allowance but nothing available to visit. The full $310 remains available for Day 3.
4. The planner calls the existing day optimizer in date order. Each day starts at Grand Central with the same daily hours. To spread the nine demo attractions out, it divides the number of distinct remaining eligible places by the dates left, rounds up and allows at least all of today's required visits. Exclusions apply to the entire trip. A day with no suitable stops shows free time. This approach is fast and can miss a better allocation across dates.
5. [Vue](frontend/src/Itinerary.vue) requests one trip using `POST /api/trips`. The ordered `days` array contains one to five sets of commitments starting on `on`. Day tabs switch the displayed timeline and map locally. A progress update uses `POST /api/trips/{trip_id}/days/{day_number}/replan`, with day numbers starting at 1. It holds other dates fixed and returns a separate preview of the full trip.
6. Enter cumulative spending for the selected day only. Trip cost equals recorded spending plus upcoming fares and admission estimates. A blank spending field uses the previous amount plus estimated costs for newly completed visits. The remaining amount is the trip budget minus the full trip estimate.

### Step 7 walkthrough

Start with the [three-day example](#step-6-walkthrough). Apply the Day 1 delay and $7.50 spending update. Leave the resulting $105.50 plan active.

1. Select **Day 2** and choose **Regenerate Day 2**. Leave the boxes unchecked and preview. Times Square should come before St. Patrick’s Cathedral, and the estimate should stay at $105.50. Choose **Keep original** to discard this option.
2. Regenerate Day 2 again and check **Morgan Library & Museum** to skip it. The preview should show a $25 reduction. Apply it and verify that Day 1 still has the completed visit, $7.50 spent and a 10:12 AM resume time. Day 3 still includes MoMA at 3 PM.
3. Regenerate Day 2 once more and uncheck the museum to let the optimizer consider it again. A skipped place stays excluded from that day during delay replanning. It can still be used on another day if that day is regenerated.

**How regeneration works**

- [The itinerary](frontend/src/Itinerary.vue) sends the trip ID, day number and optional skip list to `POST /api/trips/{trip_id}/days/{day_number}/regenerate`. Day numbers start at one. Omit the list to retain existing skips, or send `{"skip": []}` to clear them.
- [The trip planner](backend/tripwise/trip.py) freezes other days and blocks their places. It deducts the full cost of those days and recorded spending on the selected day from the trip budget. That makes the old pending costs available for reuse exactly once.
- The new search starts at the last completed stop and the recorded resume time. It protects pending must-sees and reservations. Completed visits stay unchanged. Each proposal gets a separate ID so discarding it leaves the original trip available.
- If the optimizer returns the same visits in the same order with the same schedule, [local search](backend/tripwise/local_search.py) looks for a feasible alternative by changing the order or selection of stops. An alternative can score lower than the original. If the search finds none, the app explains this and keeps the current plan.
- Run `python3 -m unittest tests.test_regeneration tests.test_api -v` from the backend directory to check the [regeneration scenarios](backend/tests/test_regeneration.py) and the API.

### Step 8 walkthrough

Open [TripWise](http://127.0.0.1:5173/) and choose **Try sample trip**. Select **Save trip**, name it “Midtown original” and save. The sample has eight stops and an estimated cost of $98.

1. Click the clock beside Grand Central Market. Apply a 45-minute delay with $7.50 spent. Choose **Save changes**, enter “Midtown after lunch” and select **Save a copy**. The second trip has seven stops and costs $85.50.
2. Open [My trips](http://127.0.0.1:5173/#/my-trips). Both trips appear with dates, costs and progress. Restart FastAPI using the Step 5 command and refresh the page. Open the copy and check for two completed stops, the 11:02 AM resume time and the 3 PM MoMA reservation.
3. On the copy, regenerate the day and skip Morgan Library & Museum. Apply the proposal and click **Save changes** in the itinerary and again in the dialog. The copy now costs $77.50. The original still costs $98.
4. Click **Saved** to rename a trip or make another copy. Use **Edit trip** to change setup preferences and generate a fresh schedule. This starts progress over. The stored version only changes on explicit update. **New trip** starts a separate draft. Deletion in My trips requires confirmation.

**Storage and API**

[SQLite storage](backend/tripwise/storage.py) creates `backend/tripwise.sqlite3` on first use. Python includes the SQLite driver. Set `TRIPWISE_DB` to an alternate file path before launching FastAPI for a separate database. Keep the database and its transaction files out of Git. This app is intended for one traveler on a local machine. It has no login or cloud sync.

- The `catalogs` table holds versions of the Midtown catalog. A new version is added when the seed changes. Each saved record references the version used for that trip.
- The `saved_trips` table has searchable summary columns and a JSON snapshot of the itinerary. This preserves visit order, fares, travel modes, time estimates, reservations, ratings, exclusions, skipped stops, recorded spending and resume times. The API saves from its own working plan. Opening a trip restores the snapshot without running the optimizer.
- The UI keeps the current day, plan and settings in Pinia. Opening a saved itinerary URL after refresh reloads the last explicit save. Applied but unsaved changes remain temporary.

| Operation | API | Behavior |
| --- | --- | --- |
| Create or copy | `POST /api/saved-trips` | Pass a name, working plan ID and selected day. Returns a durable saved ID and revision. |
| List | `GET /api/saved-trips` | Returns summaries with the most recently updated first. |
| Open | `GET /api/saved-trips/{id}` | Returns settings, day catalogs, the saved summary and a fresh working plan. |
| Update | `PUT /api/saved-trips/{id}` | Uses the current revision to prevent overwriting a newer save from another tab. |
| Delete | `DELETE /api/saved-trips/{id}?revision=1` | Supply the actual current revision. A stale update or deletion returns HTTP 409. |

Run `python3 -m unittest tests.test_storage -v` from the backend directory. [Storage tests](backend/tests/test_storage.py) use temporary SQLite files and check for changes in the catalog, earlier progress, stale edits and independent copies.

### Step 9 walkthrough

Open the [Algorithm Lab](http://127.0.0.1:5173/#/lab) from the top navigation. Expand a route to inspect each visit time and travel mode. These fixed, single-day examples leave the current itinerary and saved trips alone.

1. **60-minute puzzle.** Greedy chooses the gallery because 5/35 is greater than 4/30. Its remaining 25 minutes cannot fit another stop. Local search replaces the gallery with the garden and library. Both exact searches confirm that 8 points is the maximum. Greedy's optimality gap is `(8 − 5) / 8 × 100 = 37.5%`.
2. **Midtown afternoon.** Choose Balanced and allow 2,000 ms for each exact solver. Compare six places on Thursday, January 14, 2027, starting at Grand Central Terminal at 11:30 with $65, a 15:00 MoMA reservation and a 17:00 finish. On a completed run the scores are 8.032 for greedy, 10.840 after local search and 11.206 for both exact solvers. The gap falls from 28.32% to 3.27%. Backtracking visits 13,866 search states, including the empty starting route. Branch and bound visits 6,530. Try changing the style to see how costs and travel affect the results.
3. **Full day in Midtown.** This uses all nine places and the sample trip commitments. Set the exact search limit to 1 ms. An interrupted search may have a feasible itinerary or no answer yet. It never proves an optimum. The lab displays gaps only when at least one exact search finishes with a positive optimum, and hides the gap for any interrupted search.

**Why the comparison works**

- [Backtracking](backend/tripwise/exact.py) tries each unused eligible place and each allowed way to get there. It uses the same [leg checks](backend/tripwise/feasibility.py) and [scoring](backend/tripwise/scoring.py) as the planner. It considers stopping at every nonempty route that satisfies the commitments. As in greedy, an empty day is a fallback when no rated stop fits and there are no commitments.
- **Branch and bound** reserves time, money and stop slots for required visits. It counts how many of the shortest optional visits could still fit with instant travel. It then awards that many of the highest remaining ratings and ignores all future penalties. This estimate can be too optimistic, but every real continuation scores at most that much. If even this score cannot beat a known route, the entire branch can be skipped. Tied routes can share the same best score.
- **Trade-off.** At each stop the number of possible orders and travel choices multiplies. For up to n places and m modes per leg there can be n! × mⁿ full routes alone. Pruning can save work, though checking the bound takes time. The interactive planner still uses greedy and local search. These examples measure quality for their specific inputs and scoring rules and give no guarantee for other dates or multi-day trips.

[The lab endpoint](backend/tripwise/lab.py) runs all four solvers with the same inputs. Try [the Midtown API example](http://127.0.0.1:8000/api/lab?scenario=midtown&style=balanced&limit_ms=2000). The limit applies separately to each exact search. Each runtime measures a single solver call on the server and excludes network and rendering time. Local search includes its greedy start. Use **Run again** to see timing variability.

Run `python3 -m unittest tests.test_exact tests.test_lab -v` from the backend directory. [Solver tests](backend/tests/test_exact.py) check 48 seeded cases against the fixed-order evaluator. [Lab tests](backend/tests/test_lab.py) cover the examples, time limits and gap rules.

### Milestones

| Step | What we’ll implement and explain | How we’ll know it works |
| --- | --- | --- |
| 1. Model a day | Represent a place, a request and a scheduled visit. Use integer minutes and cents. Start with the lunch example and explicit walking times. | We can trace the 3:05 PM arrival by hand and in a test. |
| 2. Validate a route | Build the shared evaluator before asking it to search. | Test waiting, exact closing time, one minute late, exact budget, overspending and conflicting commitments. |
| 3. Generate a plan | Add place data, travel options and greedy insertion. Test the interest-only baseline, then add style scoring. | Run the three-mode and style tests above. A style change can affect the route but cannot break a hard constraint. |
| 3a. Improve the plan | Add local search one operation at a time. Recheck all hard constraints after each change. | The one-for-two move raises the example score from 5 to 8. A move that breaks a reservation is rejected. |
| 4. Replan | Take the completed portion, actual time, current location and remaining budget. Recompute only the future. Show which stops moved, disappeared or were added. | A 45-minute delay reproduces the example. A zero-delay replay preserves the plan. A missed reservation produces a clear conflict. |
| 5. Make it interactive | Test the API with the lunch example, then connect Vue’s controls, numbered map, timeline and before/after view. Include a reset button for repeatable demos. | The API and Python tests agree on the five-minute conflict. One person can plan, simulate a delay, understand the result and reset in the browser. |
| 6. Plan multiple days | Call the day optimizer for each date. Track scheduled places, actual spending, planned costs and future commitments separately. Add a day selector and trip totals. | Test one, three and five days. Check the $450 example, date-specific closures, no repeats and no double charging. |
| 7. Regenerate one day | Keep other days fixed. Release only the selected day’s flexible visits and costs before recalculating it. | A change to Day 2 preserves Day 1 history and Day 3 bookings, with the whole trip still within budget. |
| 8. Save and reopen trips | Connect the Vue saved trips view to FastAPI and SQLite. Save the full itinerary and completed progress. | Save two trips, restart the backend and reopen both. Check that editing one preserves the other and that reopening never changes stops or charges fares twice. |
| 9. Measure quality | Build the backtracking solver, add branch and bound and display measured comparisons with greedy and local search. | Both exact solvers agree. Local search never lowers the greedy score. A timed-out search never claims a proven optimum. |

**First working milestone** — the single-day demo in steps 1–5. Steps 6–8 add the multi-day experience and saved trips. Step 9 gives us evidence for deciding whether to improve the algorithm.

**Later candidates** — moving visits across dates after a delay, unexpected closures, budget changes and a walking limit. Choose additions based on what the first demo and benchmarks reveal.

## Proposed Google Maps integration

1. Replace the hub picker for new trips with a blank Google Places Autocomplete field for an NYC address, hotel or landmark. Validate the selected location against the five boroughs, including addresses near city limits. Display the selected origin on a Google map. Save its place ID and resolve display data as needed under Google's storage rules. Support older trips with hub IDs. If lookup fails, keep the traveler on the selection step with a retry.
2. Pass the chosen origin into the optimizer on every day. Compare estimated walking, transit and driving times for shortlisted candidates through Google Routes. Treat taxi fares as separate estimates. Test two hotel origins against the same fixed reservation, then save, reopen and replan from each.
3. Match local attraction IDs to Google place IDs. Before finalizing the itinerary, check the selected venues' operating status and opening intervals for the visit date. Check that the full visit fits. If a venue closes early, try another time or stop and explain the change. For dates beyond current opening hours coverage, label the source and recheck closer to departure.
4. Store venue-verified admission, reservation policy, last-entry times, official booking link and review date in the local catalog. Display ticket costs and booking reminders when choosing a stop and in the itinerary. Treat a timed slot as confirmed only when the traveler records it. Keep missing prices unknown.
5. For crowd information, offer a Google Maps link where available. The public Places API does not expose the consumer Popular Times chart or live busyness. Any future crowd-aware ranking needs a source with permitted access, coverage and timestamps. Historical estimates and live observations should have distinct labels.

References: [Places Autocomplete](https://developers.google.com/maps/documentation/places/web-service/place-autocomplete), [Place fields](https://developers.google.com/maps/documentation/places/web-service/reference/rest/v1/places), [Places policies](https://developers.google.com/maps/documentation/places/web-service/policies), [Routes](https://developers.google.com/maps/documentation/routes/quick-reference).
