<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { storeToRefs } from 'pinia'
import { ArrowLeft, ArrowRight, CalendarDays, CarFront, Check, Clock3, Footprints,
  LoaderCircle, LockKeyhole, MapPin, Minus, Plus, Sparkles, Star, TrainFront, X,
  Compass, Scale, Wallet, Leaf, Timer, LocateFixed } from 'lucide-vue-next'
import { clock, minutes, money, loadPlaces, tripDates, styles, useTrip } from './trip'
import DayTabs from './DayTabs.vue'
import RouteMap from './RouteMap.vue'

const trip = useTrip()
const { draft, step, error, busy } = storeToRefs(trip)
const router = useRouter()
const selected = ref('')
const loading = ref(false)
const index = ref(0)
const dates = computed(() => tripDates(draft.value))
const catalogs = ref([])
const catalog = computed(() => catalogs.value[index.value])
const choices = computed(() => draft.value.days[index.value])
const taken = computed(() => {
  const assigned = {}
  draft.value.days.forEach((day, i) => {
    if (i === index.value) return
    if (day.must_visit) assigned[day.must_visit] = i + 1
    if (day.reservation) assigned[day.reservation.place_id] = i + 1
  })
  return assigned
})
function resizeTrip(count) {
  const days = draft.value.days
  index.value = 0
  if (count < days.length) days.splice(count)
  while (days.length < count) days.push({ must_visit: null, reservation: null })
}
function selectDay(i) {
  index.value = i
  selected.value = ''
  error.value = ''
}
const steps = ['Trip details', 'Preferences', 'Places']
const modes = { walk: ['Walking', Footprints], subway: ['Subway', TrainFront], taxi: ['Taxi', CarFront] }
const styleIcons = { balanced: Scale, explorer: Compass, budget: Wallet, relaxed: Leaf, efficient: Timer }
const available = computed(() => catalog.value?.places.filter(p => p.hours) || [])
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
    const data = await loadPlaces(dates.value)
    if (current === sequence) catalogs.value = data
  } catch (e) {
    if (current === sequence) error.value = e.message
  } finally {
    if (current === sequence) loading.value = false
  }
}
watch([() => draft.value.on, () => draft.value.days.length], loadCatalog, { immediate: true })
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
  choices.value.must_visit = choices.value.must_visit === id ? null : id
  f.excluded = f.excluded.filter(key => key !== id)
}
function toggleExcluded(id) {
  const f = draft.value
  if (choices.value.must_visit === id) choices.value.must_visit = null
  f.excluded = f.excluded.includes(id) ? f.excluded.filter(key => key !== id) : [...f.excluded, id]
}
function book(id) {
  const f = draft.value
  choices.value.reservation = id ? { place_id: id, start_minute: choices.value.reservation?.start_minute ?? 900 } : null
  f.excluded = f.excluded.filter(key => key !== id)
}
function select(id) {
  selected.value = id
  document.getElementById('place-' + id)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
}
async function next() {
  const f = draft.value
  if (!catalog.value) return loadCatalog()
  if (f.start_minute >= f.end_minute) return error.value = 'Choose a finish time after the start time.'
  if (!f.allowed_modes.length) return error.value = 'Select at least one way to get around.'
  if (step.value < 2) return backTo(step.value + 1)
  for (const [i, day] of f.days.entries()) {
    const closed = catalogs.value[i].places.find(p => !p.hours &&
      (p.id === day.must_visit || p.id === day.reservation?.place_id))
    if (closed || (day.reservation && day.reservation.start_minute == null)) {
      selectDay(i)
      error.value = closed ? closed.name + ' is closed that day. Change the date or remove the commitment.'
        : 'Choose a reservation time for this day.'
      return
    }
  }
  if (await trip.generate(false, catalogs.value)) router.push(trip.itineraryPath)
}
</script>

<template>
  <main class="shell builder" :class="{ exploring: step === 2 }">
    <aside v-if="step < 2" class="cover">
      <div class="cover-copy">
        <div class="eyebrow"><MapPin/> Midtown Manhattan</div>
        <h1>New York City</h1>
        <p>Up to five days, planned around you.</p>
      </div>
    </aside>
    <RouteMap v-else-if="catalog" :catalog="catalog" :selected="selected"
              :must="choices.must_visit" :excluded="[...draft.excluded, ...Object.keys(taken)]" @select="select" />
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
          <div class="transport grid grid-cols-3 gap-2">
            <button v-for="([title, icon], key) in modes" :key="key" type="button"
              :aria-pressed="draft.allowed_modes.includes(key)" @click="toggleMode(key)">
              <component :is="icon"/>{{ title }}
              <Check v-if="draft.allowed_modes.includes(key)"/>
            </button>
          </div>
        </div>
        <p class="note flex items-center gap-2"><LocateFixed/> Each day starts at Grand Central Terminal</p>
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
        <p class="sub">Star one must-see per day. Use × to skip a place for the entire trip.</p>
        <DayTabs :dates="dates" :selected="index" @select="selectDay"/>
        <div class="flex items-end gap-3">
          <label class="flex-1 min-w-0">Fixed reservation
            <div class="field"><LockKeyhole/>
              <select :value="choices.reservation?.place_id ?? ''" @change="book($event.target.value)">
                <option value="">None</option>
                <option v-for="p in catalog.places" :key="p.id" :value="p.id" :disabled="!p.hours || !!taken[p.id]">{{ p.name }}</option>
              </select>
            </div>
          </label>
          <label v-if="choices.reservation">Start time
            <div class="field"><input type="time" required :value="choices.reservation.start_minute == null ? '' : clock(choices.reservation.start_minute)"
              @change="choices.reservation.start_minute = minutes($event.target.value)"></div>
          </label>
        </div>
        <div class="places">
          <div v-for="p in catalog.places" :key="p.id" :id="'place-' + p.id" class="place flex gap-2 items-center"
               :class="{ highlighted: selected === p.id, dim: !p.hours || taken[p.id] || draft.excluded.includes(p.id) }">
            <button type="button" class="grow text-left" @click="selected=p.id">
              <strong>{{ p.name }}</strong>
              <small>{{ taken[p.id] ? 'Assigned to Day ' + taken[p.id] : p.hours || 'Closed this day' }} · {{ p.minutes }} min · {{ p.admission_cents ? money(p.admission_cents) : 'Free' }}</small>
            </button>
            <button type="button" class="icon" :disabled="!!taken[p.id] || (!p.hours && choices.must_visit !== p.id)"
              :aria-label="'Must visit ' + p.name" :aria-pressed="choices.must_visit===p.id" @click="toggleMust(p.id)"><Star/></button>
            <button type="button" class="icon" :disabled="!!taken[p.id] || p.id === choices.reservation?.place_id"
              :aria-label="'Exclude ' + p.name" :aria-pressed="draft.excluded.includes(p.id)" @click="toggleExcluded(p.id)"><X/></button>
          </div>
        </div>
        <p class="note">{{ available.length }} places open · Regular hours and estimated costs</p>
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
