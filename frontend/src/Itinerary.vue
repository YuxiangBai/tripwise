<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Clock3, Check, X, Footprints, TrainFront, CarFront, Ship, Star, LockKeyhole, MapPin,
  ArrowRight, LoaderCircle, TimerReset, Receipt, Map as MapIcon, List, CircleCheck, RotateCcw, Shuffle, Printer } from 'lucide-vue-next'
import { bookingsFor, setBookings, mustSees, useTrip, request, prettyDate, money, admission, clock, minutes, styles } from './trip'
import { bookingPolicies } from './bookingPolicies'
import SaveTrip from './SaveTrip.vue'
import PrintItinerary from './PrintItinerary.vue'
import DayTabs from './DayTabs.vue'
import RouteMap from './RouteMap.vue'

const trip = useTrip()
const router = useRouter()
const route = useRoute()
const viewing = computed(() => route.name === 'saved-view')
const active = computed(() => viewing.value ? trip.viewed : trip.active)
async function finishEditing() {
  if ((trip.unsaved || trip.draftChanged) && !window.confirm('Discard your unsaved edits and view the saved trip?')) return
  const id = trip.active.saved.id
  await router.push(trip.itineraryPath)
  if (route.name === 'saved-view' && trip.viewed?.saved.id === id) trip.beginSavedEdit(trip.viewed)
}
const itinerary = computed(() => active.value?.plan)
const index = computed(() => active.value.index)
const plan = computed(() => itinerary.value.days[index.value])
const placeInfo = computed(() => new Map(active.value.catalogs[index.value].places.map(p => [p.id, p])))
const choices = computed(() => active.value.settings.days[index.value])
const isMust = id => mustSees(choices.value).includes(id) || active.value.settings.flexible_must?.includes(id)
const isBooked = id => bookingsFor(choices.value).some(b => b.place_id === id)
const multi = computed(() => itinerary.value.days.length > 1)
const dates = computed(() => itinerary.value.days.map(d => d.on))
const mustSummary = computed(() => {
  const requested = new Set([...(active.value.settings.flexible_must ?? []), ...active.value.settings.days.flatMap(mustSees)])
  const groups = itinerary.value.days.map((day, index) => ({
    index, stops: day.stops.filter(stop => requested.has(stop.place_id))
  })).filter(group => group.stops.length)
  const scheduled = new Set(groups.flatMap(group => group.stops.map(stop => stop.place_id)))
  const names = new Map(active.value.catalogs.flatMap(c => c.places.map(p => [p.id, p.name])))
  return { total: requested.size, count: scheduled.size, groups,
    missing: [...requested].filter(id => !scheduled.has(id)).map(id => names.get(id) ?? id) }
})
async function showMust(dayIndex, id) {
  selectDay(dayIndex)
  showMap.value = false
  selected.value = id
  await nextTick()
  select(id)
  document.getElementById('stop-' + id)?.focus({ preventScroll: true })
}
const selected = ref('')
const weekday = new Intl.DateTimeFormat('en-US', { weekday: 'long' })
const schedulingNote = computed(() => {
  const id = selected.value
  if (!id || !isMust(id)) return ''
  const stop = plan.value.stops.find(s => s.place_id === id)
  if (!stop) return ''
  const dayName = i => weekday.format(new Date(dates.value[i] + 'T12:00:00'))
  const date = dayName(index.value)
  const hours = placeInfo.value.get(id)
  const closed = active.value.catalogs.flatMap((catalog, i) =>
    i !== index.value && catalog.places.find(p => p.id === id)?.hours === null ? [dayName(i)] : [])
  const lines = []
  if (isBooked(id)) lines.push('Your fixed reservation sets the visit time.')
  else if (mustSees(choices.value).includes(id)) lines.push('You pinned this must-see to Day ' + (index.value + 1) + '.')
  else {
    lines.push('You let TripWise choose the day.')
    if (closed.length) lines.push(stop.name + ' is closed on ' + closed.join(' and ') + '.')
  }
  if (hours?.hours) {
    const label = hours.hours_kind === 'window' ? 'suggested visiting hours' : 'listed opening hours'
    lines.push('On ' + date + ', its ' + label + ' are ' + hours.hours.replace('-', '–') + '.')
  }
  lines.push('Your visit is scheduled for ' + date + ' from ' + clock(stop.start_minute) + ' to ' + clock(stop.end_minute) + '.')
  const nextBooking = plan.value.stops.find(s => s.start_minute >= stop.end_minute && isBooked(s.place_id))
  if (nextBooking) lines.push('Your next reservation is ' + nextBooking.name + ' at ' + clock(nextBooking.start_minute) + '.')
  return lines.join(' ')
})
const showMap = ref(false)
const mobileLayout = window.matchMedia('(max-width: 850px)')
const mapRequested = ref(!mobileLayout.matches)
function syncMapLayout() {
  if (!mobileLayout.matches) mapRequested.value = true
}
function toggleMap() {
  mapRequested.value = true
  showMap.value = !showMap.value
}
const dialog = ref()
const mode = ref('delay')
const regenerating = computed(() => mode.value === 'regenerate')
const booking = computed(() => mode.value === 'booking')
const bookingStop = ref(null)
const bookingStart = ref('')
const bookingEnd = ref('')
const skip = ref([])
const dayName = computed(() => multi.value ? 'Day ' + (index.value + 1) : 'day')
const finished = computed(() => plan.value.completed > 0 && plan.value.completed === plan.value.stops.length)
const optionalStops = computed(() => {
  const day = plan.value
  const upcoming = day.stops.slice(day.completed)
    .filter(s => !isMust(s.place_id) && !isBooked(s.place_id))
    .map(s => ({ id: s.place_id, name: s.name }))
  const skipped = active.value.catalogs[index.value].places.filter(p => day.skipped.includes(p.id))
  return [...upcoming, ...skipped]
})
const delay = ref(45)
const completed = ref(0)
const spending = ref('')
const reply = ref(null)
const problem = ref('')
const loading = ref(false)
const travelLabel = source => ({ google: 'Google Routes', mta: 'MTA timetable' })[source] ?? 'TripWise estimate'
const icons = { walk: Footprints, subway: TrainFront, taxi: CarFront, ferry: Ship }
const revised = computed(() => reply.value?.preview.days[index.value])
const lunchIndex = computed(() => plan.value.lunch ? plan.value.stops.findIndex(s => s.start_minute >= plan.value.lunch[1]) : -1)
const lunchText = computed(() => plan.value.lunch && 'Lunch break · ' + plan.value.lunch.map(clock).join(' – '))
function waitMinutes(stop) {
  const [start, end] = plan.value.lunch ?? [0, 0]
  return stop.start_minute - stop.arrival_minute - Math.max(0, Math.min(end, stop.start_minute) - Math.max(start, stop.arrival_minute))
}
function printTrip() {
  window.print()
}
function selectDay(i) {
  active.value.index = i
  selected.value = ''
  reply.value = null
}
const updates = computed(() => {
  if (!reply.value) return []
  const future = revised.value.stops
  const changes = []
  for (const old of plan.value.stops.slice(completed.value)) {
    const now = future.find(s => s.place_id === old.place_id)
    if (!now) changes.push({ name: old.name, text: 'Removed' })
    else {
      const details = []
      if (old.start_minute !== now.start_minute) details.push(clock(old.start_minute) + ' → ' + clock(now.start_minute))
      if (old.end_minute !== now.end_minute) details.push('Ends ' + clock(old.end_minute) + ' → ' + clock(now.end_minute))
      if (old.travel_minutes !== now.travel_minutes) details.push('Travel ' + old.travel_minutes + ' → ' + now.travel_minutes + ' min')
      if (old.mode !== now.mode) details.push(old.mode + ' → ' + now.mode)
      if (details.length) changes.push({ name: old.name, text: details.join('\n') })
    }
  }
  for (const stop of future) {
    if (!plan.value.stops.some(s => s.place_id === stop.place_id)) {
      changes.push({ name: stop.name, text: 'Added at ' + clock(stop.start_minute) })
    }
  }
  return changes
})
onMounted(() => {
  mobileLayout.addEventListener('change', syncMapLayout)
  syncMapLayout()
  if (!active.value) router.replace('/plan')
})
onBeforeUnmount(() => mobileLayout.removeEventListener('change', syncMapLayout))
function select(id) {
  selected.value = id
  document.getElementById('stop-' + id)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
}
const alternatives = ref([])
const swapStop = ref(null)
const swapPosition = ref(0)
async function openReplacement(stop) {
  swapStop.value = stop
  swapPosition.value = plan.value.stops.indexOf(stop)
  alternatives.value = []
  openChange('replace')
  loading.value = true
  try {
    alternatives.value = await request('trips/' + itinerary.value.id + '/days/' + (index.value + 1) +
      '/replacements?place_id=' + encodeURIComponent(stop.place_id))
  } catch (e) { problem.value = e.message }
  finally { loading.value = false }
}
function replacementName(option) {
  return option.preview.days[index.value]?.stops[swapPosition.value]?.name
}
function openBooking(stop) {
  bookingStop.value = stop
  bookingStart.value = clock(stop.start_minute)
  bookingEnd.value = clock(stop.end_minute % 1440)
  openChange('booking')
}
function openChange(action, count = plan.value.completed) {
  mode.value = action
  skip.value = [...plan.value.skipped]
  completed.value = count
  spending.value = ''
  delay.value = 45
  reply.value = null
  problem.value = ''
  dialog.value.showModal()
  dialog.value.scrollTop = 0
}
async function preview() {
  loading.value = true
  problem.value = ''
  try {
    const path = 'trips/' + itinerary.value.id + '/days/' + (index.value + 1)
    let proposal
    if (booking.value) {
      const start = minutes(bookingStart.value)
      const end = bookingEnd.value === '00:00' ? 1440 : minutes(bookingEnd.value)
      if (start == null || end == null || end <= start) throw new Error('Choose an end time after the start time.')
      proposal = await request(path + '/booking', { place_id: bookingStop.value.place_id, start_minute: start, end_minute: end })
    } else if (regenerating.value) {
      proposal = await request(path + '/regenerate', { skip: skip.value })
    } else {
      proposal = await request(path + '/replan', {
        completed: completed.value, delay_minutes: delay.value,
        spent_cents: spending.value === '' ? null : Math.round(spending.value * 100)
      })
    }
    if (!dialog.value?.open) return
    reply.value = proposal
    dialog.value.scrollTop = 0
  } catch (e) { problem.value = e.message }
  finally { loading.value = false }
}
function setPlan(next) {
  next.days.forEach((day, i) => {
    const bookings = bookingsFor(day)
    if (JSON.stringify(bookings) !== JSON.stringify(bookingsFor(itinerary.value.days[i]))) {
      setBookings(trip.active.settings.days[i], bookings.map(b => ({ ...b })))
      if (trip.draft.days[i]) setBookings(trip.draft.days[i], bookings.map(b => ({ ...b })))
    }
  })
  trip.active.plan = next
}
function apply() {
  setPlan(reply.value.preview)
  reply.value = null
  selected.value = ''
  dialog.value.close()
  window.scrollTo(0, 0)
}
function reset() {
  setPlan(trip.active.original)
  selected.value = ''
  showMap.value = false
}
</script>

<template>
  <main class="shell itinerary" v-if="active">
    <div class="summary flex items-end justify-between flex-wrap gap-4">
      <div>
        <div class="eyebrow">{{ viewing ? 'Saved trip · ' : route.name === 'saved-edit' ? 'Editing trip · ' : '' }}{{ prettyDate(plan.on) }} · {{ styles[active.settings.style][0] }}</div>
        <h2 class="trip-title">{{ active.saved?.name || (multi ? itinerary.days.length + ' days in NYC' : 'Your day in NYC') }}</h2>
      </div>
      <div class="day-actions flex flex-wrap items-center gap-3">
        <RouterLink v-if="viewing" :to="route.path + '/edit'" class="primary">{{ trip.active?.saved?.id === active.saved.id && (trip.unsaved || trip.draftChanged) ? 'Resume edits' : 'Edit trip' }}</RouterLink>
        <SaveTrip v-else/>
        <button v-if="route.name === 'saved-edit'" type="button" class="link" @click="finishEditing">
          {{ trip.unsaved || trip.draftChanged ? 'Discard edits' : 'Done editing' }}
        </button>
        <button type="button" class="secondary" @click="printTrip"><Printer aria-hidden="true"/> Print / Save PDF</button>
        <button v-if="!viewing && itinerary.id !== active.original.id" class="link" @click="reset" :disabled="loading"><RotateCcw/> Reset {{ multi ? 'trip' : 'day' }}</button>
        <button v-if="!viewing && (!finished || plan.skipped.length)" class="secondary" @click="openChange('regenerate')" :disabled="loading"><Shuffle/> Regenerate {{ dayName }}</button>
        <button v-if="!viewing && plan.stops.length" class="primary" @click="openChange('delay')" :disabled="loading"><TimerReset/> Running late?</button>
      </div>
    </div>
    <p v-if="!viewing && trip.draftChanged" class="note" role="status">
      Your trip details have changed. <RouterLink class="link" :to="trip.plannerPath">Return to trip details</RouterLink>
      and generate the updated itinerary before saving.
    </p>
    <div v-if="multi" class="trip-totals flex flex-wrap" aria-label="Trip totals">
      <div><small>Trip estimate</small><strong>{{ money(itinerary.total_cents) }} of {{ money(active.settings.budget_cents) }}</strong></div>
      <div><small>Spent so far</small><strong>{{ money(itinerary.spent_cents) }}</strong></div>
      <div><small>Upcoming costs</small><strong>{{ money(itinerary.pending_cents) }}</strong></div>
      <div><small>Unallocated</small><strong>{{ money(itinerary.remaining_cents) }}</strong></div>
    </div>
    <p v-if="active.catalogs[index].working_copy_only" class="note" role="status">
      Showing your browser copy. If the planner is offline, reconnect and refresh.
      If the working plan has expired, edit your trip to generate a new itinerary.
    </p>
    <p v-else-if="active.catalogs[index].locations_unavailable" class="note" role="status">
      Showing your saved itinerary. To recalculate while Google location lookup is unavailable,
      <RouterLink :to="active.saved ? '/plan/' + active.saved.id + '/edit' : '/plan'" class="link">edit the trip</RouterLink> and choose built-in locations.
    </p>
    <section v-if="mustSummary.total" class="must-summary" aria-labelledby="must-summary-title">
      <h3 id="must-summary-title">{{ mustSummary.count }} of {{ mustSummary.total }} must-sees scheduled</h3>
      <div v-for="group in mustSummary.groups" :key="group.index">
        <strong>Day {{ group.index + 1 }}</strong>
        <ul><li v-for="stop in group.stops" :key="stop.place_id">
          <button type="button" class="link" @click="showMust(group.index, stop.place_id)">{{ stop.name }}</button>
        </li></ul>
      </div>
      <p v-if="mustSummary.missing.length">Still to schedule · {{ mustSummary.missing.join(', ') }}</p>
    </section>
    <DayTabs :dates="dates" :selected="index" @select="selectDay"/>
    <div class="metrics flex flex-wrap">
      <span><MapPin/>{{ plan.stops.length }} {{ plan.stops.length === 1 ? 'stop' : 'stops' }}</span>
      <span><Receipt/>{{ money(plan.total_cents) }} {{ multi ? 'this day' : 'of ' + money(active.settings.budget_cents) }}</span>
      <span><Clock3/>{{ plan.travel_minutes }} min travel</span>
      <span><Footprints/>{{ plan.walking_minutes }} min walking</span>
    </div>
    <section v-if="!plan.stops.length" class="timeline">
      <strong>Free time</strong>
      <p class="note">{{ plan.skipped.length ? 'Regenerate this day to reconsider skipped stops.' : 'No new stops fit this day. Edit your trip to allow more time, raise the budget, or choose another interest.' }}</p>
    </section>
    <p v-if="!plan.stops.length && plan.lunch" class="lunch-row">{{ lunchText }}</p>
    <button v-if="plan.stops.length" class="switch secondary" @click="toggleMap">
      <List v-if="showMap"/><MapIcon v-else/> {{ showMap ? 'Show timeline' : 'Show map' }}
    </button>
    <div v-if="plan.stops.length" class="route-body" :class="{ mapping: showMap }">
      <section class="timeline" aria-label="Itinerary timeline">
        <div class="start-row flex gap-3 items-center">
          <span class="num">S</span>
          <div><small>Start · {{ clock(active.settings.start_minute) }}</small><strong>{{ active.catalogs[index].origin.name }}</strong></div>
        </div>
        <article v-for="(s,i) in plan.stops" :key="s.place_id" :id="'stop-' + s.place_id" tabindex="-1">
          <p v-if="plan.resume_minute != null && i === plan.completed" class="note">Resume at {{ clock(plan.resume_minute) }}</p>
          <p v-if="i === lunchIndex && s.arrival_minute >= plan.lunch[1]" class="lunch-row">{{ lunchText }}</p>
          <div class="transfer flex items-center gap-2">
            <component :is="icons[s.mode]"/> {{ s.travel_minutes }} min {{ s.mode }} · {{ travelLabel(s.travel_source) }}
            <span v-if="s.via">· {{ s.via }}</span>
            <span v-if="s.fare_cents">· {{ money(s.fare_cents) }}</span>
            <span v-if="waitMinutes(s) > 0">· Wait {{ waitMinutes(s) }} min</span>
          </div>
          <p v-if="i === lunchIndex && s.arrival_minute < plan.lunch[1]" class="lunch-row">{{ lunchText }}</p>
          <div class="stop flex items-center gap-2" :class="{ highlighted: selected === s.place_id }">
            <button class="grow flex items-center gap-3 text-left" @click="selected = s.place_id"
              :aria-expanded="isMust(s.place_id) ? selected === s.place_id : undefined">
              <span class="num">{{ i+1 }}</span>
              <div>
                <small>{{ clock(s.start_minute) }} – {{ clock(s.end_minute) }} · {{ admission(placeInfo.get(s.place_id) ?? s) }}</small>
                <strong>{{ s.name }}</strong>
                <small v-if="['liberty-ellis', 'staten-island-ferry'].includes(s.place_id)">Round trip · ferry and return time included</small>
                <small v-if="isMust(s.place_id)" class="tag"><Star/> Must-see</small>
                <small v-if="isBooked(s.place_id)">Estimated arrival {{ clock(s.arrival_minute) }} · {{ s.start_minute - s.arrival_minute }} min before booking</small>
                <small v-if="isBooked(s.place_id)" class="tag"><LockKeyhole/> Reservation added · {{ clock(s.start_minute) }}</small>
              </div>
            </button>
            <button v-if="!viewing && i >= plan.completed && !isMust(s.place_id) && !isBooked(s.place_id)" type="button"
              class="link" :disabled="loading" @click="openReplacement(s)">Replace stop</button>
            <button v-if="!viewing && isBooked(s.place_id) && i >= plan.completed" type="button" class="link" @click="openBooking(s)">Edit booking</button>
            <CircleCheck v-if="i < plan.completed" class="done" aria-label="Completed"/>
            <button v-else-if="!viewing" class="icon" :title="'Update progress after ' + s.name" :aria-label="'Update progress after ' + s.name"
              :disabled="loading" @click="openChange('delay', i+1)"><TimerReset/></button>
          </div>
          <aside v-if="selected === s.place_id && schedulingNote" class="schedule-note" aria-label="Scheduling explanation">
            <strong>Why this day?</strong>
            <p>{{ schedulingNote }}</p>
          </aside>
          <div v-if="bookingPolicies[s.place_id] && !isBooked(s.place_id) && i >= plan.completed"
               class="booking-guidance">
            <span class="booking-status" :class="bookingPolicies[s.place_id].status">
              Booking {{ bookingPolicies[s.place_id].status }}
            </span>
            <a :href="bookingPolicies[s.place_id].tickets" target="_blank" rel="noopener noreferrer"
               :aria-label="'Official tickets for ' + s.name">Official tickets ↗</a>
            <button v-if="!viewing" type="button" class="secondary" :aria-label="'Add booking time for ' + s.name"
              :disabled="loading" @click="openBooking(s)">Add booking time</button>
            <small v-if="bookingPolicies[s.place_id].detail">{{ bookingPolicies[s.place_id].detail }}</small>
          </div>
        </article>
        <p v-if="plan.lunch && lunchIndex < 0" class="lunch-row">{{ lunchText }}</p>
        <p v-if="plan.route_omissions?.length" class="note">After checking travel times, these stops no longer fit your day: {{ plan.route_omissions.join(', ') }}.</p>
        <p class="note mt-5">Travel times, fares and admission costs are estimates. Check water crossings, transit connections and ticket availability. Food and shopping are extra.</p>
      </section>
      <RouteMap v-if="mapRequested" :catalog="active.catalogs[index]" :stops="plan.stops" :selected="selected" @select="select"/>
    </div>
    <dialog ref="dialog" aria-label="Adjust itinerary" @cancel="loading && $event.preventDefault()">
      <button class="icon close" aria-label="Close" :disabled="loading" @click="dialog.close()"><X/></button>
      <section v-if="mode === 'replace' && !reply">
        <h2>Replace this stop</h2><p class="sub">{{ swapStop.name }}</p>
        <p v-if="loading" role="status">Checking alternatives…</p>
        <p v-else-if="problem" role="alert">{{ problem }}</p>
        <p v-else-if="!alternatives.length">No replacement fits around your other stops. Try replacing a different stop or editing this day’s hours.</p>
        <button v-for="option in alternatives" :key="option.preview.id" class="secondary w-full mb-2"
          @click="reply = option"><span>{{ replacementName(option) }} · Preview<br>
            <small>Day total {{ money(option.preview.days[index].total_cents) }} · {{ option.preview.days[index].travel_minutes }} min travel</small>
          </span></button>
      </section>
      <form v-else-if="!reply" @submit.prevent="preview">
        <template v-if="booking">
          <h2>{{ isBooked(bookingStop.place_id) ? 'Edit booking time' : 'Add booking time' }}</h2>
          <p class="sub">{{ bookingStop.name }} · {{ prettyDate(plan.on) }}</p>
        </template>
        <template v-else-if="regenerating">
          <h2>Regenerate {{ dayName }}</h2>
          <p class="sub">Keep completed visits, must-sees and reservations. {{ multi ? 'Other days stay the same.' : '' }}</p>
        </template>
        <template v-else>
          <h2>Update {{ multi ? dayName : 'your day' }}</h2>
          <p class="sub">We’ll keep completed visits and protect reservations.</p>
        </template>
        <fieldset :disabled="loading">
          <template v-if="booking">
            <div class="grid grid-cols-2 gap-3">
              <label>Booked start time<div class="field"><input type="time" required v-model="bookingStart"></div></label>
              <label>Booked end time<div class="field"><input type="time" required v-model="bookingEnd"></div></label>
            </div>
          </template>
          <template v-else-if="regenerating">
            <div v-if="optionalStops.length" class="skip-options">
              <p class="label">Skip on this day</p>
              <p class="note">Check places to skip. Uncheck a skipped place to consider it again. Leave all unchecked to try another route.</p>
              <label v-for="stop in optionalStops" :key="stop.id">
                <input type="checkbox" v-model="skip" :value="stop.id" @change="problem = ''">
                {{ stop.name }}
              </label>
            </div>
            <p v-else class="note">We’ll check if another route fits your remaining time and budget.</p>
          </template>
          <template v-else>
            <label>Last completed stop
              <div class="field">
                <select v-model="completed">
                  <option v-if="plan.completed === 0" :value="0">Still at {{ active.catalogs[index].origin.name }}</option>
                  <option v-for="(s,i) in plan.stops" :key="s.place_id" :value="i+1" :disabled="i+1 < plan.completed">
                    {{ clock(s.end_minute) }} · {{ s.name }}
                  </option>
                </select>
              </div>
            </label>
            <div class="grid grid-cols-2 gap-3">
              <label>Extra minutes<div class="field"><input type="number" min="0" max="1440" required v-model.number="delay"></div></label>
              <label>Spent today ($)<div class="field"><input type="number" min="0" step="0.01" placeholder="Use estimate" v-model.number="spending"></div></label>
            </div>
          </template>
          <p role="alert" v-if="problem">{{ problem }}</p>
          <button class="primary w-full mt-6" :disabled="loading">
            <LoaderCircle v-if="loading" class="animate-spin"/> Preview changes <ArrowRight/>
          </button>
        </fieldset>
      </form>
      <template v-else>
        <h2>{{ regenerating ? 'Proposed ' + dayName : 'Proposed changes' }}</h2>
        <p v-if="booking" class="sub">{{ bookingStop.name }} · {{ bookingStart }}–{{ bookingEnd }}</p>
        <p v-else-if="mode === 'replace'" class="sub">{{ swapStop.name }} → {{ replacementName(reply) }}</p>
        <p v-else-if="regenerating" class="sub">{{ prettyDate(plan.on) }} · {{ completed }} completed</p>
        <p v-else class="sub">Resume at {{ clock(reply.resume_minute) }} · {{ completed }} completed</p>
        <div v-if="regenerating || booking" class="new-route">
          <strong>Upcoming visits</strong>
          <p v-for="s in revised.stops.slice(completed)" :key="s.place_id">
            <time>{{ clock(s.start_minute) }}</time> {{ s.name }}
          </p>
          <p v-if="revised.stops.length === completed">Free time for the rest of the day</p>
        </div>
        <p v-if="reply.reasons.length" class="note">Original route · {{ reply.reasons[0] }}</p>
        <div v-for="fixed in bookingsFor(revised)" :key="fixed.place_id" class="note">
          <template v-for="stop in revised.stops.slice(completed).filter(s => s.place_id === fixed.place_id)" :key="stop.place_id">
            {{ stop.name }} · estimated arrival {{ clock(stop.arrival_minute) }} · booking {{ clock(stop.start_minute) }}
            ({{ travelLabel(stop.travel_source) }})
          </template>
        </div>
        <div class="updates">
          <div v-for="u in updates" :key="u.name"><strong>{{ u.name }}</strong><span>{{ u.text }}</span></div>
          <p v-if="!updates.length">{{ regenerating ? 'Your skip list changed. The schedule stays the same.' : 'Your remaining visits still fit at their scheduled times.' }}</p>
          <div><strong>Day estimate</strong><span>{{ money(plan.total_cents) }} → {{ money(revised.total_cents) }}</span></div>
          <div v-if="multi"><strong>Trip estimate</strong><span>{{ money(itinerary.total_cents) }} → {{ money(reply.preview.total_cents) }}</span></div>
        </div>
        <div class="flex gap-3">
          <button class="secondary grow" @click="dialog.close()">Keep original</button>
          <button class="primary grow" @click="apply"><Check/>Apply changes</button>
        </div>
      </template>
    </dialog>
  </main>
  <PrintItinerary v-if="active" :trip="active"/>
</template>

<style scoped>
.schedule-note { margin-top: 6px; padding: 12px 16px; border-left: 3px solid var(--teal); background: var(--soft); border-radius: 6px; }
.schedule-note p { margin-top: 4px; line-height: 1.5; }
.must-summary { margin: 16px 0; padding: 14px 18px; border-radius: 12px; background: var(--soft); }
.must-summary h3 { font-weight: 700; }
.must-summary > div { display: flex; align-items: baseline; gap: 14px; margin-top: 7px; }
.must-summary strong { white-space: nowrap; }
.must-summary ul { display: flex; flex-wrap: wrap; gap: 4px 14px; }
.must-summary button { color: var(--teal); text-decoration: underline; text-underline-offset: 3px; }
</style>
