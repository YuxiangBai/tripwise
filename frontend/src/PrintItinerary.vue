<script setup>
import { admission, bookingsFor, clock, money, mustSees, prettyDate } from './trip'
import { bookingPolicies } from './bookingPolicies'

const props = defineProps({ trip: { type: Object, required: true } })

function timeline(day, index) {
  const places = new Map(props.trip.catalogs[index].places.map(place => [place.id, place]))
  const booked = new Set(bookingsFor(day).map(booking => booking.place_id))
  const must = new Set([...mustSees(props.trip.settings.days[index]), ...(props.trip.settings.flexible_must ?? [])])
  const entries = []
  day.stops.forEach((stop, position) => {
    const id = stop.place_id
    const completed = position < day.completed
    const policy = bookingPolicies[id]
    entries.push({
      start: stop.arrival_minute - stop.travel_minutes,
      name: stop.travel_minutes + ' min ' + stop.mode + ' to ' + stop.name,
      details: [stop.via, stop.fare_cents && money(stop.fare_cents) + ' fare'].filter(Boolean),
      type: 'travel'
    }, {
      start: stop.start_minute, end: stop.end_minute, name: stop.name,
      type: booked.has(id) ? 'reservation' : 'visit',
      details: [
        completed && 'Completed', must.has(id) && 'Must-see',
        booked.has(id) && 'Estimated arrival ' + clock(stop.arrival_minute),
        !completed && !booked.has(id) && policy && 'Booking ' + policy.status,
        id.startsWith('booking:') ? money(stop.admission_cents) + ' booking cost' : admission(places.get(id) ?? stop)
      ].filter(Boolean),
      tickets: !completed && !booked.has(id) && policy?.tickets
    })
  })
  if (day.lunch) entries.push({ start: day.lunch[0], end: day.lunch[1], name: 'Lunch break', type: 'break' })
  if (day.resume_minute != null && day.completed < day.stops.length)
    entries.unshift({ start: day.resume_minute, name: 'Resume itinerary', type: 'resume' })
  return entries.sort((a, b) => a.start - b.start)
}
</script>

<template>
  <main class="print-itinerary" aria-label="Printable trip itinerary">
    <section v-for="(day, index) in trip.plan.days" :key="day.on" class="paper-day">
      <header>
        <p class="paper-brand">TripWise · New York City</p>
        <h1 v-if="index === 0">{{ trip.saved?.name || 'Your NYC itinerary' }}</h1>
        <p v-if="index === 0">Trip estimate {{ money(trip.plan.total_cents) }} · Budget {{ money(trip.settings.budget_cents) }}</p>
        <h2>Day {{ index + 1 }} · {{ prettyDate(day.on) }}</h2>
        <p><strong>Start at {{ clock(trip.settings.start_minute) }}</strong> · {{ trip.catalogs[index].origin.name }}</p>
        <p>Day estimate {{ money(day.total_cents) }} · {{ day.travel_minutes }} min travel</p>
      </header>
      <ol>
        <li v-for="(entry, i) in timeline(day, index)" :key="i" :class="entry.type">
          <span class="paper-time">{{ clock(entry.start) }}<template v-if="entry.end != null">–{{ clock(entry.end) }}</template></span>
          <div>
            <span v-if="entry.type === 'reservation'" class="paper-tag">Fixed reservation</span>
            <strong>{{ entry.name }}</strong>
            <p v-if="entry.details?.length">{{ entry.details.join(' · ') }}</p>
            <a v-if="entry.tickets" :href="entry.tickets">Official tickets</a>
          </div>
        </li>
      </ol>
      <p v-if="!day.stops.length">Free time · No sightseeing stops scheduled.</p>
      <p class="paper-note">All times are local to New York. Travel times, fares, and visit costs are estimates.</p>
    </section>
  </main>
</template>

<style>
.print-itinerary { display: none; }
@page tripwise { margin: 15mm; }
@media print {
  #app:has(> .print-itinerary) > :not(.print-itinerary) { display: none !important; }
  body:has(.print-itinerary) { background: white; }
  .print-itinerary { display: block; page: tripwise; color: #162a28; font: 10pt/1.4 Arial, sans-serif; overflow-wrap: anywhere; }
  .paper-day + .paper-day { break-before: page; }
  .paper-day header { break-inside: avoid; break-after: avoid; padding-bottom: 8pt; }
  .paper-day .paper-brand { color: #31504b; font-weight: bold; letter-spacing: .04em; }
  .paper-day h1, .paper-day h2 { font-family: Georgia, serif; letter-spacing: -.025em; }
  .paper-day h1 { margin: 5pt 0; font-size: 23pt; }
  .paper-day h2 { margin: 10pt 0 4pt; font-size: 16pt; }
  .paper-day ol { list-style: none; padding: 0; margin: 0; }
  .paper-day li { display: grid; grid-template-columns: 76pt 1fr; gap: 8pt; border-top: .6pt solid #b8c5c0; padding: 5pt 0; break-inside: avoid; }
  .paper-time { font-variant-numeric: tabular-nums; }
  .paper-day li.travel { padding: 3pt 0; font-size: 9pt; color: #394b49; }
  .paper-day li.travel strong { font-weight: normal; }
  .paper-day li.reservation { border-left: 2pt solid #31504b; padding-left: 5pt; }
  .paper-tag { display: block; font-size: 8pt; font-weight: bold; text-transform: uppercase; }
  .paper-day a { text-decoration: underline; }
  .paper-note { margin-top: 10pt; font-size: 8pt; }
}
</style>
