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

**Steps 1–2 complete.** The first example calculates arrival times by hand. The second uses the shared route evaluator. To reproduce both examples and the tests from the project root, run

```sh
cd backend
python3 -m examples.lunch_delay
python3 -m examples.check_route
python3 -m unittest -v
```

**How Step 2 works.** For a fixed order of places, the checker keeps a table of possible departure times after each stop. When two schedules reach the same stop and finish at the same time, the cheaper one can afford every remaining option that the other can. This works with fixed travel times, independent fares and free waiting. Different finish times stay in the table because an earlier arrival can protect a later reservation.

The checker currently returns the cheapest feasible schedule, breaking ties by earliest finish. It uses unique place names as keys and a single opening interval per place. Step 3 will choose the stops and order. When introducing style scores, revisit the table so it preserves alternatives that save walking or travel time even if they cost more.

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
