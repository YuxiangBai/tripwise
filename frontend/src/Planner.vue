<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { storeToRefs } from 'pinia'
import { ArrowLeft, ArrowRight, CalendarDays, CarFront, Check, Clock3, Footprints,
  LoaderCircle, LockKeyhole, MapPin, Minus, Plus, Sparkles, Star, TrainFront, X,
  Compass, Scale, Wallet, Leaf, Timer, LocateFixed, Search, Ship } from 'lucide-vue-next'
import { bookingsFor, setBookings, mustSees, clock, minutes, admission, request, loadPlaces, tripDates, styles, useTrip } from './trip'
import DayTabs from './DayTabs.vue'
import { mapsKey } from './googleMaps'
import StartingPlace from './StartingPlace.vue'
import RouteMap from './RouteMap.vue'

const trip = useTrip()
const { draft, step, error, busy, draftDay: index } = storeToRefs(trip)
const router = useRouter()
const route = useRoute()
const plannerAlert = ref(null)
watch(error, async message => {
  if (message) {
    await nextTick()
    plannerAlert.value?.scrollIntoView({ block: 'nearest' })
  }
})
const useBuiltInStart = ref(!mapsKey || (!!draft.value.origin_id && !draft.value.origin_id.startsWith('google:')))
function switchStartingMethod() {
  useBuiltInStart.value = !useBuiltInStart.value
  draft.value.origin_id = ''
  error.value = ''
}
const dailySettingsOpen = ref(false)
const selected = ref('')
const loading = ref(false)
const dates = computed(() => tripDates(draft.value))
const catalogs = ref([])
const catalog = computed(() => catalogs.value[index.value])
const startGroups = computed(() => {
  const groups = new Map()
  for (const point of catalog.value?.starting_points ?? []) {
    const group = point.id.startsWith('start:') ? point.borough : 'Transit hubs'
    if (!groups.has(group)) groups.set(group, [])
    groups.get(group).push(point)
  }
  return groups
})
const sharedStartName = computed(() => catalogs.value.find((c, i) => !draft.value.days[i].start_location)?.origin.name || "Trip starting point")
const choices = computed(() => draft.value.days[index.value])
const starred = computed(() => [...new Set([...(draft.value.flexible_must ?? []), ...draft.value.days.flatMap(mustSees)])])
const pinnedDay = id => draft.value.days.findIndex(day => mustSees(day).includes(id))
const bookedDay = id => draft.value.days.findIndex(day => bookingsFor(day).some(b => b.place_id === id))
function clearMust(id) {
  const f = draft.value
  for (const day of f.days) day.must_visit = mustSees(day).filter(key => key !== id)
  f.flexible_must = (f.flexible_must ?? []).filter(key => key !== id)
}
function setMustDay(id, dayIndex) {
  clearMust(id)
  const f = draft.value
  if (dayIndex === -1) f.flexible_must.push(id)
  if (dayIndex >= 0) f.days[dayIndex].must_visit.push(id)
}
const bookings = computed(() => [...bookingsFor(choices.value)].sort((a,b) => a.start_minute - b.start_minute))
const hasBooking = (day, id) => bookingsFor(day).some(b => b.place_id === id)
const taken = computed(() => {
  const assigned = {}
  draft.value.days.forEach((day, i) => {
    if (i === index.value) return
    for (const id of mustSees(day)) assigned[id] = i + 1
    for (const b of bookingsFor(day)) assigned[b.place_id] = i + 1
  })
  return assigned
})
function resizeTrip(count) {
  const days = draft.value.days
  index.value = 0
  if (count < days.length) {
    const released = days.splice(count).flatMap(mustSees)
    draft.value.flexible_must = [...new Set([...(draft.value.flexible_must ?? []), ...released])]
  }
  while (days.length < count) days.push({ must_visit: [], reservation: null })
}
function selectDay(i) {
  index.value = i
  selected.value = ''
  error.value = ''
}
const steps = ['Trip details', 'Preferences', 'Places']
const modes = { walk: ['Walking', Footprints], subway: ['Subway', TrainFront], taxi: ['Taxi', CarFront], ferry: ['Ferry', Ship] }
const styleIcons = { balanced: Scale, explorer: Compass, budget: Wallet, relaxed: Leaf, efficient: Timer }
const query = ref('')
const borough = ref('')
const category = ref('')
const freeOnly = ref(false)
const tripRows = computed(() => catalogs.value.map(c => new Map(c.places.map(p => [p.id, p]))))
const places = computed(() => (catalogs.value[0]?.places ?? []).map(p =>
  tripRows.value.map(rows => rows.get(p.id)).find(row => row?.available) ?? p))
const availableOn = (id, i) => tripRows.value[i]?.get(id)?.available
const movablePins = computed(() => draft.value.days.flatMap((day, i) => mustSees(day).flatMap(id => {
  const row = tripRows.value[i]?.get(id)
  if (!row || row.available || bookedDay(id) >= 0) return []
  const otherDays = dates.value.flatMap((_, j) => j !== i && availableOn(id, j) ? [j + 1] : [])
  return otherDays.length ? [{ id, name: row.name, day: i + 1, closed: !row.hours, otherDays }] : []
})))
function releasePin(id) {
  setMustDay(id, -1)
  error.value = ''
}
const weekday = new Intl.DateTimeFormat('en-US', { weekday: 'short' })
const tripPrices = computed(() => {
  const prices = new Map()
  for (const place of places.value) {
    const booking = bookedDay(place.id)
    const fixed = booking >= 0 ? booking : pinnedDay(place.id)
    const eligible = tripRows.value.flatMap((rows, i) => {
      const row = rows.get(place.id)
      return row?.available && (fixed < 0 || fixed === i) ? [{ i, row }] : []
    })
    const labels = new Set(eligible.map(({ row }) => admission(row)))
    const label = labels.size > 1 ? eligible.map(({ i, row }) =>
      weekday.format(new Date(dates.value[i] + 'T12:00:00')) + ' ' + admission(row)).join(' · ')
      : labels.values().next().value ?? 'No available date'
    prices.set(place.id, { label, free: eligible.some(({ row }) => row.admission_cents === 0) })
  }
  return prices
})
const boroughs = computed(() => [...new Set(places.value.map(p => p.borough))].sort())
const categories = computed(() => [...new Set(places.value.map(p => p.category))].sort())
const filtering = computed(() => query.value || borough.value || category.value || freeOnly.value)
const visible = computed(() => {
  const term = query.value.trim().toLowerCase()
  return places.value.filter(p =>
    (!borough.value || p.borough === borough.value) &&
    (!category.value || p.category === category.value) &&
    (!freeOnly.value || tripPrices.value.get(p.id).free) &&
    [p.name, p.neighborhood, p.borough, ...(p.aliases ?? [])].some(s => s?.toLowerCase().includes(term)))
})
const hiddenCommitments = computed(() => places.value.filter(p =>
  (starred.value.includes(p.id) || bookedDay(p.id) >= 0) &&
  !visible.value.some(match => match.id === p.id)))
function clearFilters() {
  query.value = ''
  borough.value = ''
  category.value = ''
  freeOnly.value = false
}
async function revealPlace(id) {
  clearFilters()
  await nextTick()
  select(id)
  document.querySelector('#place-' + CSS.escape(id) + ' button')?.focus({ preventScroll: true })
}
const outsidePlaces = ref({})
const editingVenue = ref(null)
const venueLookups = new WeakMap()
function toggleVenue(booking) {
  venueLookups.delete(booking)
  editingVenue.value = editingVenue.value === booking ? null : booking
}
const isOutside = booking => booking?.place_id === '' || booking?.place_id?.startsWith('booking:')
function outsideRow(booking) {
  const place = outsidePlaces.value[booking?.place_id]
  return place && { ...place, minutes: booking.end_minute - booking.start_minute, admission_cents: booking.cost_cents ?? 0 }
}
function withBookings(data, day) {
  const rows = bookingsFor(day).map(outsideRow).filter(Boolean)
  return rows.length ? { ...data, places: [...data.places, ...rows] } : data
}
const mapCatalog = computed(() => withBookings({ ...catalog.value, places: visible.value }, choices.value))
const availability = p => {
  if (bookedDay(p.id) >= 0) return 'Reserved on Day ' + (bookedDay(p.id) + 1)
  if (dates.value.length > 1 && p.available)
    return 'Available ' + dates.value.map((_, i) => availableOn(p.id, i) ? 'Day ' + (i + 1) : null).filter(Boolean).join(', ')
  if (p.browse_only) return 'Browse only'
  if (!p.hours) return 'Closed on trip dates'
  return (p.hours_kind === 'window' ? 'Suggested ' : '') + p.hours
}
const ratings = computed(() => Object.keys(draft.value.ratings))
let sequence = 0
onBeforeUnmount(() => { sequence++ })
async function loadCatalog() {
  const current = ++sequence
  error.value = ''
  catalogs.value = []
  loading.value = false
  if (!dates.value.length) return
  if (dates.value.some(date => date.startsWith('+'))) {
    error.value = 'Choose an earlier start date.'
    return
  }
  loading.value = true
  try {
    const data = await loadPlaces(dates.value, "nyc", draft.value.allowed_modes.includes("ferry"), draft.value.origin_id, draft.value.days)
    if (current !== sequence) return
    catalogs.value = data
    for (const b of draft.value.days.flatMap(bookingsFor)) {
      const id = b.place_id
      if (id?.startsWith('booking:') && !outsidePlaces.value[id]) {
        outsidePlaces.value[id] = await request('reservation-location?place_id=' + encodeURIComponent(id))
      }
    }
  } catch (e) {
    if (current === sequence) {
      error.value = e.message
      if (!catalog.value && draft.value.origin_id?.startsWith('google:')) {
        step.value = 0
        if (!mapsKey) useBuiltInStart.value = false
      }
    }
  } finally {
    if (current === sequence) loading.value = false
  }
}
watch([() => draft.value.origin_id, () => draft.value.on, () => JSON.stringify(draft.value.days.map(day => day.start_location)), () => draft.value.allowed_modes.includes("ferry")], loadCatalog, { immediate: true })
function backTo(index) {
  error.value = ''
  step.value = index
  window.scrollTo(0, 0)
}
function toggleMode(mode) {
  const list = draft.value.allowed_modes
  draft.value.allowed_modes = list.includes(mode) ? list.filter(i => i !== mode) : [...list, mode]
}
function toggleMust(id) {
  const f = draft.value
  if (starred.value.includes(id)) clearMust(id)
  else setMustDay(id, -1)
  f.excluded = f.excluded.filter(key => key !== id)
}
function toggleExcluded(id) {
  const f = draft.value
  clearMust(id)
  f.excluded = f.excluded.includes(id) ? f.excluded.filter(key => key !== id) : [...f.excluded, id]
}
function addBooking(event) {
  const id = event.target.value
  event.target.value = ''
  if (!id) return
  const last = bookings.value.at(-1)
  const start = last ? Math.min(1438, bookingEnd(last, catalog.value) + 30) : 900
  const duration = catalog.value.places.find(p => p.id === id)?.minutes ?? 60
  setBookings(choices.value, [...bookings.value, { place_id: id === 'outside' ? '' : id,
    start_minute: start, end_minute: Math.min(1439, start + duration) }])
  draft.value.excluded = draft.value.excluded.filter(key => key !== id)
}
function useCatalogVenue(booking, id) {
  if (!id) return
  const { cost_cents, ...details } = booking
  setBookings(choices.value, bookings.value.map(b => b === booking ? { ...details, place_id: id } : b))
  draft.value.excluded = draft.value.excluded.filter(key => key !== id)
  error.value = ''
}
function removeBooking(booking) {
  setBookings(choices.value, bookings.value.filter(b => b !== booking))
}
async function selectOutside(booking, googleId) {
  const day = choices.value
  if (!googleId) return
  const lookup = Symbol()
  venueLookups.set(booking, lookup)
  const current = () => bookingsFor(day).includes(booking) && venueLookups.get(booking) === lookup
  error.value = ''
  const id = 'booking:' + googleId
  try {
    const place = outsidePlaces.value[id] ?? await request('reservation-location?place_id=' + encodeURIComponent(id))
    if (!current()) return
    if ((id !== booking.place_id && hasBooking(day, id)) || taken.value[id]) throw new Error('You already have a booking for this place. Edit that booking or choose another venue.')
    outsidePlaces.value[id] = place
    booking.place_id = id
    booking.cost_cents ??= 0
    editingVenue.value = null
  } catch (e) { if (current()) error.value = e.message }
}
function bookingEnd(booking, data) {
  if (booking.end_minute !== undefined) return booking.end_minute
  return booking.start_minute + (data.places.find(p => p.id === booking.place_id)?.minutes ?? 60)
}
function extendDay(booking) {
  const end = bookingEnd(booking, catalog.value)
  if (window.confirm('Finish Day ' + (index.value + 1) + ' at ' + clock(end) + '?')) choices.value.finish_override = end
}
function bookingHoursMessage(b, data, day = choices.value) {
  if (!b.place_id || b.start_minute == null) return ''
  const end = bookingEnd(b, data)
  if (end <= b.start_minute) return ''
  const f = draft.value
  if (b.start_minute < f.start_minute)
    return `This reservation starts at ${clock(b.start_minute)}. Your trip day starts at ${clock(f.start_minute)}.`
  const finish = day.finish_override ?? f.end_minute
  if (end > finish)
    return `This reservation ends at ${clock(end)}, ${end - finish} min after your day ends at ${clock(finish)}.`
  return ''
}
function select(id) {
  selected.value = id
  document.getElementById('place-' + id)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
}
async function next() {
  const f = draft.value
  if (!f.on) return error.value = 'Choose a start date for your trip.'
  if (!f.origin_id) return error.value = 'Choose a starting location for your trip.'
  if (!catalog.value) return loadCatalog()
  if (f.start_minute == null || f.end_minute == null) return error.value = 'Enter both the start and finish time for your trip.'
  if (f.start_minute >= f.end_minute) return error.value = 'Choose a finish time after the start time.'
  if (!f.allowed_modes.length) return error.value = 'Select at least one way to get around.'
  if (step.value < 2) return backTo(step.value + 1)
  for (const [i, day] of f.days.entries()) {
    const closed = catalogs.value[i].places.find(p => !p.available &&
      (mustSees(day).includes(p.id) || hasBooking(day, p.id)))
    const invalid = bookingsFor(day).find(b => !b.place_id || b.start_minute == null || bookingEnd(b, catalogs.value[i]) <= b.start_minute)
    if (invalid) {
      selectDay(i)
      error.value = !invalid.place_id ? 'Choose your reservation venue.' : 'Reservation end time must be after its start time.'
      return
    }
    const outsideHours = bookingsFor(day).find(b => bookingHoursMessage(b, catalogs.value[i], day))
    if (outsideHours) {
      selectDay(i)
      await nextTick()
      document.getElementById('hours-' + outsideHours.place_id)?.focus()
      return
    }
    if (closed) {
      selectDay(i)
      if (movablePins.value.some(pin => pin.id === closed.id && pin.day === i + 1)) {
        await nextTick()
        document.getElementById('release-pin-' + closed.id)?.focus()
        return
      }
      error.value = 'Day ' + (i + 1) + ' · ' + closed.name + ' is unavailable on this day with your travel choices. Choose another date, place, or way to get there.'
      return
    }
  }
  const editId = route.params.savedId
  if (await trip.generate(false, catalogs.value.map((data, i) => withBookings(data, f.days[i])), editId)) {
    router.push(editId ? trip.itineraryPath + '/edit' : trip.itineraryPath)
  }
}
</script>

<template>
  <main class="shell builder" :class="{ exploring: step === 2 }">
    <aside v-if="step < 2" class="cover">
      <div class="cover-copy">
        <div class="eyebrow"><MapPin/> All five boroughs</div>
        <h1>New York City</h1>
        <p>Up to five days, planned around you.</p>
      </div>
    </aside>
    <RouteMap v-else-if="catalog" :catalog="mapCatalog" :selected="selected"
              :must="starred" :excluded="draft.excluded" @select="select" />
    <form class="setup" @submit.prevent="next">
      <p v-if="route.name === 'edit-settings'" class="edit-notice">
        Editing <strong>{{ trip.active.saved.name }}</strong>. Generating a new route starts progress over.
        Your saved trip stays unchanged until you save again.
      </p>
      <div class="stepper flex items-center">
        <template v-for="(name, i) in steps" :key="name">
          <div v-if="i" class="step-line"></div>
          <button type="button" :disabled="step <= i || busy" :class="{ current: step >= i }"
                  :aria-current="step === i ? 'step' : undefined" @click="backTo(i)">
            <span><Check v-if="step > i"/><template v-else>{{ i+1 }}</template></span>{{ name }}
          </button>
        </template>
      </div>
      <fieldset :disabled="busy" v-if="step === 0">
        <h2>Plan your trip</h2>
        <p class="sub">Set your daily hours, total budget and ways to get around.</p>
        <StartingPlace v-if="!useBuiltInStart" :name="draft.origin_id && sharedStartName"
          @select="draft.origin_id = $event"/>
        <label v-else>Starting point from the NYC list
          <div class="field"><LocateFixed/>
            <select :required="!!catalog" v-model="draft.origin_id">
              <option disabled value="">Choose a starting location</option>
              <optgroup v-for="[group, points] in startGroups" :key="group" :label="group">
                <option v-for="p in points" :key="p.id" :value="p.id">{{ p.name }}</option>
              </optgroup>
            </select>
          </div>
        </label>
        <button v-if="mapsKey || !useBuiltInStart" type="button" class="link mt-2" @click="switchStartingMethod">
          {{ useBuiltInStart ? 'Search for an address with Google' : 'Choose a built-in starting point' }}
        </button>
        <div class="dates-row grid grid-cols-2 gap-4">
          <label>Start date
            <div class="field"><CalendarDays/><input type="date" v-model="draft.on" max="9999-12-31" required></div>
          </label>
          <label>Trip length
            <div class="field">
              <select :value="draft.days.length" @change="resizeTrip(Number($event.target.value))">
                <option v-for="n in 5" :key="n" :value="n">{{ n }} {{ n === 1 ? 'day' : 'days' }}</option>
              </select>
            </div>
          </label>
        </div>
        <div class="grid grid-cols-2 gap-4">
          <label v-for="key in ['start_minute', 'end_minute']" :key="key">
            {{ key === 'start_minute' ? 'Start time' : 'End time' }}
            <div class="field"><Clock3/><input type="time" required :value="draft[key] == null ? '' : clock(draft[key])"
              @change="draft[key] = minutes($event.target.value)"></div>
          </label>
        </div>
        <details class="day-settings" @toggle="dailySettingsOpen = $event.target.open">
          <summary>Customize individual days</summary>
          <DayTabs :dates="dates" :selected="index" @select="selectDay"/>
          <label>Day {{ index + 1 }} starting point
            <div class="field"><select :value="choices.start_location || ''" @change="choices.start_location = $event.target.value || null">
              <option value="">Use trip starting point</option>
              <option v-if="choices.start_location?.startsWith('google:')" :value="choices.start_location">{{ catalog?.origin.name || 'Selected address' }}</option>
              <optgroup v-for="[group, points] in startGroups" :key="group" :label="group">
                <option v-for="p in points" :key="p.id" :value="p.id">{{ p.name }}</option>
              </optgroup>
            </select></div>
          </label>
          <StartingPlace v-if="dailySettingsOpen && mapsKey" :key="index" :name="choices.start_location?.startsWith('google:') && catalog?.origin.name || undefined" label="Search for a different starting address"
            @select="choices.start_location = $event || null"/>
          <label>Day {{ index + 1 }} lunch break
            <div class="field"><select :value="choices.lunch_minutes ?? 0" @change="choices.lunch_minutes = Number($event.target.value)">
              <option v-for="n in [0, 30, 45, 60]" :key="n" :value="n">{{ n ? n + ' minutes' : 'No scheduled break' }}</option>
            </select></div>
          </label>
          <p v-if="choices.finish_override">Day {{ index + 1 }} ends at {{ clock(choices.finish_override) }}.
            <button type="button" class="link" @click="delete choices.finish_override">Use trip finish time</button>
          </p>
        </details>
        <label>Trip budget <span class="hint">USD</span>
          <div class="budget flex items-center gap-5">
            <input type="range" min="0" max="500" step="5" :value="draft.budget_cents / 100"
              :style="{ '--progress': Math.min(100, draft.budget_cents / 500) + '%' }"
              @input="draft.budget_cents = Number($event.target.value) * 100" aria-label="Trip budget slider">
            <div class="field amount">$<input type="number" required min="0" step="1"
              aria-label="Trip budget in dollars" :value="draft.budget_cents / 100"
              @input="draft.budget_cents = Number($event.target.value) * 100"></div>
          </div>
        </label>
        <div>
          <p class="label">Transportation <span class="hint">Choose any</span></p>
          <div class="transport grid grid-cols-2 gap-2">
            <button v-for="([title, icon], key) in modes" :key="key" type="button"
              :aria-pressed="draft.allowed_modes.includes(key)" @click="toggleMode(key)">
              <component :is="icon"/>{{ title }}
              <Check v-if="draft.allowed_modes.includes(key)"/>
            </button>
          </div>
        </div>
      </fieldset>
      <fieldset :disabled="busy" v-else-if="step === 1">
        <h2>Make it yours</h2>
        <p class="sub">Rate your interests from 0 to 5. A zero skips optional visits.</p>
        <div class="ratings grid grid-cols-2 gap-x-5">
          <div v-for="key in ratings" :key="key" class="flex items-center justify-between capitalize">
            {{ key }}
            <div class="counter flex items-center">
              <button type="button" :aria-label="'Less ' + key" :disabled="!draft.ratings[key]" @click="draft.ratings[key]--"><Minus/></button>
              <b>{{ draft.ratings[key] }}</b>
              <button type="button" :aria-label="'More ' + key" :disabled="draft.ratings[key] === 5" @click="draft.ratings[key]++"><Plus/></button>
            </div>
          </div>
        </div>
        <p class="label">Travel style</p>
        <div class="styles grid gap-2">
          <button v-for="([name, desc], key) in styles" :key="key" type="button"
            :aria-pressed="draft.style === key" @click="draft.style = key">
            <component :is="styleIcons[key]"/><strong>{{ name }}</strong>
            <span>{{ desc }}</span><Check v-if="draft.style === key"/>
          </button>
        </div>
      </fieldset>
      <fieldset v-else-if="catalog" :disabled="busy">
        <h2>Places for your trip</h2>

        <p class="booking-hint">Star your must-sees once for the whole trip. TripWise picks a day for each one. Use × to skip a place throughout your trip.</p>
        <label class="field mt-4">
          <Search/><input type="search" aria-label="Search attractions" placeholder="Search by place, neighborhood or borough"
            v-model="query" @input="selected = ''" @keydown.enter.prevent>
        </label>
        <div class="grid grid-cols-2 gap-3">
          <label>Borough
            <div class="field"><select v-model="borough">
              <option value="">All boroughs</option>
              <option v-for="b in boroughs" :key="b">{{ b }}</option>
            </select></div>
          </label>
          <label>Category
            <div class="field"><select v-model="category" class="capitalize">
              <option value="">All categories</option>
              <option v-for="c in categories" :key="c" :value="c">{{ c }}</option>
            </select></div>
          </label>
        </div>
        <div class="flex justify-between items-center gap-2">
          <label><input type="checkbox" v-model="freeOnly"> Free entry only</label>
          <button type="button" v-if="filtering" class="underline" @click="clearFilters">Clear filters</button>
        </div>
        <p v-for="p in hiddenCommitments" :key="p.id" class="note">
          {{ [starred.includes(p.id) && 'Must-see', bookedDay(p.id) >= 0 && 'Reservation'].filter(Boolean).join(' · ') }} · {{ p.name }}
          <button type="button" class="underline" @click="revealPlace(p.id)">Show in list</button>
        </p>
        <div v-if="starred.length || draft.excluded.length" class="selection-summary">
          <p v-if="starred.length"><strong>Trip must-sees ({{ starred.length }})</strong>
            {{ places.filter(p => starred.includes(p.id)).map(p => p.name).join(', ') }}</p>
          <p v-if="draft.excluded.length"><strong>Skipped this trip ({{ draft.excluded.length }})</strong>
            {{ places.filter(p => draft.excluded.includes(p.id)).map(p => p.name).join(', ') }}</p>
        </div>
        <div v-for="pin in movablePins" :key="pin.id" class="pin-conflict">
          <p><strong>{{ pin.name }}</strong> is {{ pin.closed ? 'closed' : 'unavailable with your travel choices' }} on Day {{ pin.day }}.
            Available on {{ pin.otherDays.map(n => 'Day ' + n).join(', ') }}.</p>
          <button type="button" class="link" :id="'release-pin-' + pin.id" @click="releasePin(pin.id)">Let TripWise choose another day</button>
        </div>
        <p class="results-count" aria-live="polite">
          {{ visible.length }} of {{ places.length }} places · {{ visible.filter(p => p.available).length }} available during your trip
        </p>
        <div class="places">
          <p v-if="!visible.length" class="note">No matching places. Try clearing a filter or changing your search.</p>
          <div v-for="p in visible" :key="p.id" :id="'place-' + p.id" class="place"
               :class="{ highlighted: selected === p.id }">
            <div class="flex gap-2 items-center">
              <button type="button" class="grow text-left" @click="selected = selected === p.id ? '' : p.id"
                      :aria-expanded="selected === p.id">
                <strong :class="{ 'line-through': draft.excluded.includes(p.id) }">{{ p.name }}</strong>
                <small>{{ p.neighborhood }} · {{ p.borough }}</small>
                <small v-if="starred.includes(p.id) && dates.length > 1 && bookedDay(p.id) < 0 && pinnedDay(p.id) < 0">Any day · Expand to pin a date</small>
                <small>{{ availability(p) }} · {{ p.minutes }} min · {{ tripPrices.get(p.id).label }}</small>
              </button>
              <button v-if="!p.browse_only || starred.includes(p.id)" type="button" class="icon"
                :disabled="!p.available && !starred.includes(p.id)"
                :aria-label="'Must visit ' + p.name" :aria-pressed="starred.includes(p.id)" @click="toggleMust(p.id)"><Star/></button>
              <button v-if="!p.browse_only" type="button" class="icon"
                :disabled="bookedDay(p.id) >= 0"
                :aria-label="'Exclude ' + p.name" :aria-pressed="draft.excluded.includes(p.id)" @click="toggleExcluded(p.id)"><X/></button>
            </div>
            <label v-if="starred.includes(p.id) && dates.length > 1 && bookedDay(p.id) < 0 && (selected === p.id || pinnedDay(p.id) >= 0)" class="pin-day">
              Schedule this visit
              <select :value="pinnedDay(p.id)" @change="setMustDay(p.id, Number($event.target.value))">
                <option :value="-1">Any day · TripWise chooses</option>
                <option v-for="(date, i) in dates" :key="date" :value="i" :disabled="!availableOn(p.id, i)">Day {{ i + 1 }} · {{ date }}</option>
              </select>
            </label>
            <div v-if="selected === p.id" class="place-details">
              <p v-if="p.browse_only">Browse only · {{ p.browse_only === 'ferry' ? 'Enable Ferry in Trip details to schedule this visit.' : 'Check access before scheduling.' }}</p>
              <p>{{ p.note }}</p>
              <a :href="p.source" target="_blank" rel="noopener noreferrer">Visitor information ↗</a> · Reviewed {{ p.checked_on }}
            </div>
          </div>
        </div>
        <p v-if="filtering" class="note">Filters only change the list you see. Your trip selections still apply.</p>
        <section class="booking-section" aria-labelledby="bookings-heading">
          <h3 id="bookings-heading">Reservations by day</h3>
          <p class="booking-hint">Choose the date of your booking to add or edit its venue and time.</p>
          <DayTabs :dates="dates" :selected="index" @select="selectDay"/>
        <article v-for="(b, position) in bookings" :key="b.place_id || position" class="reservation-row">
          <header class="booking-header">
            <span class="booking-icon"><LockKeyhole aria-hidden="true"/></span>
            <strong>{{ outsidePlaces[b.place_id]?.name || catalog.places.find(p => p.id === b.place_id)?.name || (b.place_id ? 'Saved reservation venue' : 'New reservation') }}</strong>
          </header>
          <div class="booking-actions">
            <button v-if="b.place_id" type="button" class="link" :aria-expanded="editingVenue === b" @click="toggleVenue(b)">
              {{ editingVenue === b ? 'Cancel venue change' : 'Change venue' }}
            </button>
            <button type="button" class="link" @click="removeBooking(b)">Remove</button>
          </div>
          <div v-if="!b.place_id || editingVenue === b" class="booking-picker">
            <StartingPlace v-if="mapsKey" label="Search Google Maps for a venue" @select="selectOutside(b, $event)"/>
            <label>{{ mapsKey ? 'Or choose from TripWise places' : 'Choose from TripWise places' }}
              <div class="field"><select value="" @change="useCatalogVenue(b, $event.target.value)">
                <option value="">Select a place</option>
                <option v-for="p in catalog.places" :key="p.id" :value="p.id"
                  :disabled="!p.available || !!taken[p.id] || hasBooking(choices, p.id)">{{ p.name }}</option>
              </select></div>
            </label>
          </div>
          <div class="grid grid-cols-2 gap-3">
            <label>Start time
              <div class="field"><input type="time" required :value="b.start_minute == null ? '' : clock(b.start_minute)"
                @change="b.start_minute = minutes($event.target.value)"></div>
            </label>
            <label>End time
              <div class="field"><input type="time" required :value="bookingEnd(b, catalog) == null ? '' : clock(bookingEnd(b, catalog) % 1440)"
                @change="b.end_minute = $event.target.value === '00:00' ? 1440 : minutes($event.target.value)"></div>
            </label>
          </div>
          <div v-if="bookingHoursMessage(b, catalog)" :id="'hours-' + b.place_id" tabindex="-1" role="status" class="note">
            {{ bookingHoursMessage(b, catalog) }}
            <button v-if="b.start_minute >= draft.start_minute && bookingEnd(b, catalog) > (choices.finish_override ?? draft.end_minute)"
              type="button" class="link" @click="extendDay(b)">Extend Day {{ index + 1 }} to {{ clock(bookingEnd(b, catalog)) }}</button>
            <button v-else type="button" class="link" @click="backTo(0)">Edit daily hours</button>
          </div>
          <label v-if="isOutside(b)">Booking cost (USD)
            <div class="field"><input type="number" min="0" step="0.01" :value="(b.cost_cents ?? 0) / 100"
              @input="b.cost_cents = Math.round(Number($event.target.value) * 100)"></div>
          </label>
        </article>
        <label class="add-booking">
          <span class="sr-only">Add a reservation</span>
          <div class="field"><Plus aria-hidden="true"/>
            <select value="" @change="addBooking">
              <option value="">{{ bookings.length ? 'Add another reservation' : 'Add a reservation' }}</option>
              <option v-if="mapsKey" :disabled="bookings.some(b => !b.place_id)" value="outside">Search for another venue…</option>
              <option v-for="p in catalog.places" :key="p.id" :value="p.id"
                :disabled="!p.available || !!taken[p.id] || hasBooking(choices, p.id)">{{ p.name }}</option>
            </select>
          </div>
        </label>
        </section>
      </fieldset>
      <p ref="plannerAlert" role="alert" v-if="error">{{ error }}</p>
      <div class="actions flex gap-3">
        <button v-if="step" type="button" class="secondary" :disabled="busy" @click="backTo(step-1)"><ArrowLeft/>Back</button>
        <button type="submit" class="primary grow" :disabled="busy || loading">
          <LoaderCircle v-if="busy || loading" class="animate-spin"/>
          <Sparkles v-else-if="step === 2"/>
          {{ busy ? 'Planning your trip…' : loading ? 'Loading…' : !catalog ? 'Retry' : step === 2 ? 'Generate itinerary' : 'Continue' }}
          <ArrowRight v-if="step !== 2 && !busy"/>
        </button>
      </div>
    </form>
  </main>
</template>

<style scoped>
.booking-section { margin: 24px 0; padding: 20px; border: 1px solid var(--faint); border-radius: 16px; background: #fff; }
.pin-conflict { margin: 12px 0; padding: 12px 14px; background: #fff1e5; border-radius: 9px; }
.pin-conflict button { margin-top: 6px; text-decoration: underline; }
.pin-day { margin-top: 8px; font-size: 13px; }
.pin-day select { margin-left: 6px; padding: 5px; border: 1px solid var(--faint); border-radius: 6px; background: white; }
.booking-section h3 { font-size: 19px; font-weight: 700; }
.booking-hint { margin: 4px 0 12px; color: var(--muted); font-size: 14px; }
.reservation-row { display: grid; gap: 12px; margin: 12px 0; padding: 16px; border: 1px solid #c9d9d4; border-radius: 14px; background: #fff; }
.booking-header { display: flex; align-items: flex-start; gap: 10px; line-height: 1.4; }
.booking-header strong { overflow-wrap: anywhere; }
.booking-icon { flex: none; padding: 5px; border-radius: 7px; background: #edf6f1; color: var(--teal); }
.booking-icon svg { width: 16px; height: 16px; }
.booking-actions { display: flex; flex-wrap: wrap; gap: 16px; }
.booking-actions button { font-size: 13px; }
.booking-picker { display: grid; gap: 10px; }
.add-booking .field { border-style: dashed; color: var(--teal); }
.add-booking select { color: var(--teal); font-weight: 650; }
.reservation-row input { min-width: 0; }
</style>
