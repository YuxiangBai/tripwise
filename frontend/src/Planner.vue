<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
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
const { draft, step, error, busy } = storeToRefs(trip)
const router = useRouter()
const useBuiltInStart = ref(!mapsKey || (!!draft.value.origin_id && !draft.value.origin_id.startsWith('google:')))
function switchStartingMethod() {
  useBuiltInStart.value = !useBuiltInStart.value
  draft.value.origin_id = ''
  error.value = ''
}
const selected = ref('')
const loading = ref(false)
const index = ref(0)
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
const choices = computed(() => draft.value.days[index.value])
const starred = computed(() => mustSees(choices.value))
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
  if (count < days.length) days.splice(count)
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
const places = computed(() => catalog.value?.places ?? [])
const boroughs = computed(() => [...new Set(places.value.map(p => p.borough))].sort())
const categories = computed(() => [...new Set(places.value.map(p => p.category))].sort())
const filtering = computed(() => query.value || borough.value || category.value || freeOnly.value)
const visible = computed(() => {
  const term = query.value.trim().toLowerCase()
  return places.value.filter(p =>
    (!borough.value || p.borough === borough.value) &&
    (!category.value || p.category === category.value) &&
    (!freeOnly.value || p.admission_cents === 0) &&
    [p.name, p.neighborhood, p.borough, ...(p.aliases ?? [])].some(s => s?.toLowerCase().includes(term)))
})
const hiddenCommitments = computed(() => places.value.filter(p =>
  (starred.value.includes(p.id) || hasBooking(choices.value, p.id)) &&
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
  if (taken.value[p.id]) return 'Assigned to Day ' + taken.value[p.id]
  if (p.browse_only) return 'Browse only'
  if (!p.hours) return 'Closed this day'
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
    const data = await loadPlaces(dates.value, "nyc", draft.value.allowed_modes.includes("ferry"), draft.value.origin_id)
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
watch([() => draft.value.origin_id, () => draft.value.on, () => draft.value.days.length, () => draft.value.allowed_modes.includes("ferry")], loadCatalog, { immediate: true })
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
  choices.value.must_visit = starred.value.includes(id) ? starred.value.filter(key => key !== id) : [...starred.value, id]
  f.excluded = f.excluded.filter(key => key !== id)
}
function toggleExcluded(id) {
  const f = draft.value
  choices.value.must_visit = starred.value.filter(key => key !== id)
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
  const replacement = { ...booking, place_id: '', cost_cents: booking.cost_cents ?? 0 }
  const position = bookingsFor(day).indexOf(booking)
  const next = [...bookingsFor(day)]
  next[position] = replacement
  setBookings(day, next)
  const pending = bookingsFor(day)[position]
  error.value = ''
  if (!googleId) return
  const id = 'booking:' + googleId
  try {
    const place = outsidePlaces.value[id] ?? await request('reservation-location?place_id=' + encodeURIComponent(id))
    if (!bookingsFor(day).includes(pending)) return
    if (hasBooking(day, id) || taken.value[id]) throw new Error('This venue is already assigned to a booking.')
    outsidePlaces.value[id] = place
    pending.place_id = id
  } catch (e) { if (bookingsFor(day).includes(pending)) error.value = e.message }
}
function bookingEnd(booking, data) {
  if (booking.end_minute !== undefined) return booking.end_minute
  return booking.start_minute + (data.places.find(p => p.id === booking.place_id)?.minutes ?? 60)
}
function bookingHoursMessage(b, data) {
  if (!b.place_id || b.start_minute == null) return ''
  const end = bookingEnd(b, data)
  if (end <= b.start_minute) return ''
  const f = draft.value
  if (b.start_minute < f.start_minute)
    return `This reservation starts at ${clock(b.start_minute)}. Your trip day starts at ${clock(f.start_minute)}.`
  if (end > f.end_minute)
    return `This reservation ends at ${clock(end)}, ${end - f.end_minute} min after your day ends at ${clock(f.end_minute)}.`
  return ''
}
function select(id) {
  selected.value = id
  document.getElementById('place-' + id)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
}
async function next() {
  const f = draft.value
  if (!f.origin_id) return error.value = 'Choose a starting location for your trip.'
  if (!catalog.value) return loadCatalog()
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
    const outsideHours = bookingsFor(day).find(b => bookingHoursMessage(b, catalogs.value[i]))
    if (outsideHours) {
      selectDay(i)
      await nextTick()
      document.getElementById('hours-' + outsideHours.place_id)?.focus()
      return
    }
    if (closed) {
      selectDay(i)
      error.value = closed ? closed.name + ' is unavailable with these dates and travel modes.'
        : 'Choose a reservation time for this day.'
      return
    }
  }
  if (await trip.generate(false, catalogs.value.map((data, i) => withBookings(data, f.days[i])))) router.push(trip.itineraryPath)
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
              :must="starred" :excluded="[...draft.excluded, ...Object.keys(taken)]" @select="select" />
    <form class="setup" @submit.prevent="next">
      <p v-if="trip.active?.saved" class="edit-notice">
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
        <StartingPlace v-if="!useBuiltInStart" :name="draft.origin_id && catalog?.origin.name"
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
        <h2>Choose your stops</h2>
        <p class="sub">Star each place you want to visit on this day. Use × to skip places across the entire trip.</p>
        <DayTabs :dates="dates" :selected="index" @select="selectDay"/>
        <div v-for="(b, position) in bookings" :key="b.place_id || position" class="reservation-row">
          <div class="flex justify-between items-center gap-2">
            <strong>{{ outsidePlaces[b.place_id]?.name || catalog.places.find(p => p.id === b.place_id)?.name || 'Reservation venue' }}</strong>
            <button class="underline" type="button" @click="removeBooking(b)">Remove</button>
          </div>
          <StartingPlace v-if="isOutside(b)" label="Reservation venue"
            :name="outsidePlaces[b.place_id]?.name" @select="selectOutside(b, $event)"/>
          <label v-if="isOutside(b)">Or choose a catalog venue for this time
            <div class="field"><select value="" @change="useCatalogVenue(b, $event.target.value)">
              <option value="">Choose a venue…</option>
              <option v-for="p in catalog.places" :key="p.id" :value="p.id"
                :disabled="!p.available || !!taken[p.id] || hasBooking(choices, p.id)">{{ p.name }}</option>
            </select></div>
          </label>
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
          <div v-if="bookingHoursMessage(b, catalog)" :id="'hours-' + b.place_id" tabindex="-1" class="note">
            {{ bookingHoursMessage(b, catalog) }}
            <button type="button" class="link" @click="backTo(0)">Edit daily hours</button>
          </div>
          <label v-if="isOutside(b)">Reservation cost to include in budget (USD)
            <div class="field"><input type="number" min="0" step="0.01" :value="(b.cost_cents ?? 0) / 100"
              @input="b.cost_cents = Math.round(Number($event.target.value) * 100)"></div>
          </label>
        </div>
        <label>Add fixed reservation
          <div class="field"><LockKeyhole/>
            <select value="" @change="addBooking">
              <option value="">Choose a venue…</option>
              <option v-if="mapsKey" :disabled="bookings.some(b => !b.place_id)" value="outside">Search for another venue…</option>
              <option v-for="p in catalog.places" :key="p.id" :value="p.id"
                :disabled="!p.available || !!taken[p.id] || hasBooking(choices, p.id)">{{ p.name }}</option>
            </select>
          </div>
        </label>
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
          {{ [starred.includes(p.id) && 'Must-see', hasBooking(choices, p.id) && 'Reservation'].filter(Boolean).join(' · ') }} · {{ p.name }}
          <button type="button" class="underline" @click="revealPlace(p.id)">Show in list</button>
        </p>
        <div v-if="starred.length || draft.excluded.length" class="selection-summary">
          <p v-if="starred.length"><strong>Must-sees this day ({{ starred.length }})</strong>
            {{ places.filter(p => starred.includes(p.id)).map(p => p.name).join(', ') }}</p>
          <p v-if="draft.excluded.length"><strong>Skipped this trip ({{ draft.excluded.length }})</strong>
            {{ places.filter(p => draft.excluded.includes(p.id)).map(p => p.name).join(', ') }}</p>
        </div>
        <p class="results-count" aria-live="polite">
          {{ visible.length }} of {{ catalog.places.length }} places · {{ visible.filter(p => p.available).length }} available on this date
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
                <small>{{ availability(p) }} · {{ p.minutes }} min · {{ admission(p) }}</small>
              </button>
              <button v-if="!p.browse_only" type="button" class="icon"
                :disabled="!!taken[p.id] || (!p.available && !starred.includes(p.id))"
                :aria-label="'Must visit ' + p.name" :aria-pressed="starred.includes(p.id)" @click="toggleMust(p.id)"><Star/></button>
              <button v-if="!p.browse_only" type="button" class="icon"
                :disabled="!!taken[p.id] || hasBooking(choices, p.id)"
                :aria-label="'Exclude ' + p.name" :aria-pressed="draft.excluded.includes(p.id)" @click="toggleExcluded(p.id)"><X/></button>
            </div>
            <div v-if="selected === p.id" class="place-details">
              <p v-if="p.browse_only">Browse only · {{ p.browse_only === 'ferry' ? 'Enable Ferry in Trip details to schedule this visit.' : 'Check access before scheduling.' }}</p>
              <p>{{ p.note }}</p>
              <a :href="p.source" target="_blank" rel="noopener noreferrer">Visitor information ↗</a> · Reviewed {{ p.checked_on }}
            </div>
          </div>
        </div>
        <p class="note">Filters apply to browsing. The planner considers places across the catalog. Each day starts with up to 10 candidates, including your commitments. The planner then checks up to four more. Select a place for visitor details.</p>
      </fieldset>
      <p role="alert" v-if="error">{{ error }}</p>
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
