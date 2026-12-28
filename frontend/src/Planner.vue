<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { storeToRefs } from 'pinia'
import { ArrowLeft, ArrowRight, CalendarDays, CarFront, Check, Clock3, Footprints,
  LoaderCircle, LockKeyhole, MapPin, Minus, Plus, Sparkles, Star, TrainFront, X,
  Compass, Scale, Wallet, Leaf, Timer, LocateFixed } from 'lucide-vue-next'
import { clock, minutes, money, request, styles, useTrip } from './trip'
import RouteMap from './RouteMap.vue'

const trip = useTrip()
const { draft, catalog, step, error, busy } = storeToRefs(trip)
const router = useRouter()
const selected = ref('')
const loading = ref(false)
const steps = ['Trip details', 'Preferences', 'Places']
const modes = { walk: ['Walking', Footprints], subway: ['Subway', TrainFront], taxi: ['Taxi', CarFront] }
const styleIcons = { balanced: Scale, explorer: Compass, budget: Wallet, relaxed: Leaf, efficient: Timer }
const available = computed(() => catalog.value?.places.filter(p => p.hours) || [])
const ratings = computed(() => Object.keys(draft.value.ratings))
let sequence = 0
onBeforeUnmount(() => { sequence++ })
async function loadCatalog(on) {
  const current = ++sequence
  error.value = ''
  catalog.value = null
  loading.value = Boolean(on)
  if (!on) return
  try {
    const data = await request('places?on=' + on)
    if (current === sequence) catalog.value = data
  } catch (e) {
    if (current === sequence) error.value = e.message
  } finally {
    if (current === sequence) loading.value = false
  }
}
watch(() => draft.value.on, loadCatalog, { immediate: true })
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
  f.must_visit = f.must_visit === id ? null : id
  f.excluded = f.excluded.filter(key => key !== id)
}
function toggleExcluded(id) {
  const f = draft.value
  if (f.must_visit === id) f.must_visit = null
  f.excluded = f.excluded.includes(id) ? f.excluded.filter(key => key !== id) : [...f.excluded, id]
}
function book(id) {
  const f = draft.value
  f.reservation = id ? { place_id: id, start_minute: f.reservation?.start_minute ?? 900 } : null
  f.excluded = f.excluded.filter(key => key !== id)
}
function select(id) {
  selected.value = id
  document.getElementById('place-' + id)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
}
async function next() {
  const f = draft.value
  if (!catalog.value) return loadCatalog(f.on)
  if (f.start_minute >= f.end_minute) return error.value = 'Choose a finish time after the start time.'
  if (!f.allowed_modes.length) return error.value = 'Select at least one way to get around.'
  if (step.value < 2) return backTo(step.value + 1)
  const closed = catalog.value.places.find(p => !p.hours &&
    (p.id === f.must_visit || p.id === f.reservation?.place_id))
  if (closed) return error.value = closed.name + ' is closed that day. Change the date or remove it from your required stops.'
  if (await trip.generate()) router.push('/itinerary')
}
</script>

<template>
  <main class="shell builder" :class="{ exploring: step === 2 }">
    <aside v-if="step < 2" class="cover">
      <div class="cover-copy">
        <div class="eyebrow"><MapPin/> Midtown Manhattan</div>
        <h1>New York City</h1>
        <p>One day, planned around you.</p>
      </div>
    </aside>
    <RouteMap v-else-if="catalog" :catalog="catalog" :selected="selected"
              :must="draft.must_visit" :excluded="draft.excluded" @select="select" />
    <form class="setup" @submit.prevent="next">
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
        <h2>Plan your day</h2>
        <p class="sub">Set your schedule, budget and ways to get around.</p>
        <label>Trip date
          <div class="field"><CalendarDays/><input type="date" v-model="draft.on" required></div>
        </label>
        <div class="grid grid-cols-2 gap-4">
          <label v-for="key in ['start_minute', 'end_minute']" :key="key">
            {{ key === 'start_minute' ? 'Start time' : 'End time' }}
            <div class="field"><Clock3/><input type="time" required :value="draft[key] == null ? '' : clock(draft[key])"
              @change="draft[key] = minutes($event.target.value)"></div>
          </label>
        </div>
        <label>Daily budget <span class="hint">USD</span>
          <div class="budget flex items-center gap-5">
            <input type="range" min="0" max="500" step="5" :value="draft.budget_cents / 100"
              :style="{ '--progress': Math.min(100, draft.budget_cents / 500) + '%' }"
              @input="draft.budget_cents = Number($event.target.value) * 100" aria-label="Daily budget slider">
            <div class="field amount">$<input type="number" required min="0" max="500" step="1"
              aria-label="Daily budget in dollars" :value="draft.budget_cents / 100"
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
        <p class="note flex items-center gap-2"><LocateFixed/> Starting from Grand Central Terminal</p>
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
        <p class="sub">Star one must-see or exclude places with ×. We’ll fill the gaps.</p>
        <div class="flex items-end gap-3">
          <label class="flex-1 min-w-0">Fixed reservation
            <div class="field"><LockKeyhole/>
              <select :value="draft.reservation?.place_id ?? ''" @change="book($event.target.value)">
                <option value="">None</option>
                <option v-for="p in catalog.places" :key="p.id" :value="p.id" :disabled="!p.hours">{{ p.name }}</option>
              </select>
            </div>
          </label>
          <label v-if="draft.reservation">Start time
            <div class="field"><input type="time" required :value="draft.reservation.start_minute == null ? '' : clock(draft.reservation.start_minute)"
              @change="draft.reservation.start_minute = minutes($event.target.value)"></div>
          </label>
        </div>
        <div class="places">
          <div v-for="p in catalog.places" :key="p.id" :id="'place-' + p.id" class="place flex gap-2 items-center"
               :class="{ highlighted: selected === p.id, dim: !p.hours || draft.excluded.includes(p.id) }">
            <button type="button" class="grow text-left" @click="selected=p.id">
              <strong>{{ p.name }}</strong>
              <small>{{ p.hours || 'Closed today' }} · {{ p.minutes }} min · {{ p.admission_cents ? money(p.admission_cents) : 'Free' }}</small>
            </button>
            <button type="button" class="icon" :disabled="!p.hours && draft.must_visit !== p.id"
              :aria-label="'Must visit ' + p.name" :aria-pressed="draft.must_visit===p.id" @click="toggleMust(p.id)"><Star/></button>
            <button type="button" class="icon" :disabled="p.id === draft.reservation?.place_id"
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
          {{ busy ? 'Planning your day…' : loading ? 'Loading…' : !catalog ? 'Retry' : step === 2 ? 'Generate itinerary' : 'Continue' }}
          <ArrowRight v-if="step !== 2 && !busy"/>
        </button>
      </div>
    </form>
  </main>
</template>
