<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Clock3, Check, X, Footprints, TrainFront, CarFront, Star, LockKeyhole, MapPin,
  ArrowRight, LoaderCircle, TimerReset, Receipt, Map, List, CircleCheck, RotateCcw } from 'lucide-vue-next'
import { useTrip, request, prettyDate, money, clock, styles } from './trip'
import RouteMap from './RouteMap.vue'

const trip = useTrip()
const router = useRouter()
const active = computed(() => trip.active)
const plan = computed(() => active.value?.plan)
const selected = ref('')
const showMap = ref(false)
const dialog = ref()
const delay = ref(45)
const completed = ref(0)
const spending = ref('')
const reply = ref(null)
const problem = ref('')
const loading = ref(false)
const icons = { walk: Footprints, subway: TrainFront, taxi: CarFront }
const updates = computed(() => {
  if (!reply.value) return []
  const future = reply.value.preview.stops
  const changes = []
  for (const old of plan.value.stops.slice(completed.value)) {
    const now = future.find(s => s.place_id === old.place_id)
    if (!now) changes.push({ name: old.name, text: 'Removed' })
    else {
      const details = []
      if (old.start_minute !== now.start_minute) details.push(clock(old.start_minute) + ' → ' + clock(now.start_minute))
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
  if (!active.value) router.replace('/')
})
function select(id) {
  selected.value = id
  document.getElementById('stop-' + id)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
}
function openDelay(count = plan.value.completed) {
  completed.value = count
  spending.value = ''
  delay.value = 45
  reply.value = null
  problem.value = ''
  dialog.value.showModal()
}
async function preview() {
  loading.value = true
  problem.value = ''
  try {
    reply.value = await request('plans/' + plan.value.id + '/replan', {
      completed: completed.value, delay_minutes: delay.value,
      spent_cents: spending.value === '' ? null : Math.round(spending.value * 100)
    })
  } catch (e) { problem.value = e.message }
  finally { loading.value = false }
}
function apply() {
  trip.active.plan = reply.value.preview
  trip.active.resume = reply.value.resume_minute
  selected.value = ''
  dialog.value.close()
  window.scrollTo(0, 0)
}
function reset() {
  trip.active.plan = trip.active.original
  trip.active.resume = null
  selected.value = ''
  showMap.value = false
}
</script>

<template>
  <main class="shell itinerary" v-if="active">
    <div class="summary flex items-end justify-between flex-wrap gap-4">
      <div>
        <div class="eyebrow">{{ prettyDate(active.settings.on) }} · {{ styles[active.settings.style][0] }}</div>
        <h2>Your day in Midtown</h2>
      </div>
      <div class="flex flex-wrap gap-3">
        <button v-if="active.resume != null" class="secondary" @click="reset" :disabled="loading"><RotateCcw/> Reset day</button>
        <button class="primary" @click="openDelay()" :disabled="loading"><TimerReset/> Running late?</button>
      </div>
    </div>
    <div class="metrics flex flex-wrap">
      <span><MapPin/>{{ plan.stops.length }} stops</span>
      <span><Receipt/>{{ money(plan.total_cents) }} of {{ money(active.settings.budget_cents) }}</span>
      <span><Clock3/>{{ plan.travel_minutes }} min travel</span>
      <span><Footprints/>{{ plan.walking_minutes }} min walking</span>
    </div>
    <button class="switch secondary" @click="showMap = !showMap">
      <List v-if="showMap"/><Map v-else/> {{ showMap ? 'Show timeline' : 'Show map' }}
    </button>
    <div class="route-body" :class="{ mapping: showMap }">
      <section class="timeline" aria-label="Itinerary timeline">
        <div class="start-row flex gap-3 items-center">
          <span class="num">S</span>
          <div><small>Start · {{ clock(active.settings.start_minute) }}</small><strong>Grand Central Terminal</strong></div>
        </div>
        <article v-for="(s,i) in plan.stops" :key="s.place_id" :id="'stop-' + s.place_id">
          <p v-if="active.resume != null && i === plan.completed" class="note">Resume at {{ clock(active.resume) }}</p>
          <div class="transfer flex items-center gap-2">
            <component :is="icons[s.mode]"/> {{ s.travel_minutes }} min {{ s.mode }}
            <span v-if="s.fare_cents">· {{ money(s.fare_cents) }}</span>
            <span v-if="s.arrival_minute < s.start_minute">· Wait {{ s.start_minute - s.arrival_minute }} min</span>
          </div>
          <div class="stop flex items-center gap-2" :class="{ highlighted: selected === s.place_id }">
            <button class="grow flex items-center gap-3 text-left" @click="selected = s.place_id">
              <span class="num">{{ i+1 }}</span>
              <div>
                <small>{{ clock(s.start_minute) }} – {{ clock(s.end_minute) }} · {{ s.admission_cents ? money(s.admission_cents) : 'Free' }}</small>
                <strong>{{ s.name }}</strong>
                <small v-if="s.place_id === active.settings.must_visit" class="tag"><Star/> Must-see</small>
                <small v-if="s.place_id === active.settings.reservation?.place_id" class="tag"><LockKeyhole/> Reservation</small>
              </div>
            </button>
            <CircleCheck v-if="i < plan.completed" class="done" aria-label="Completed"/>
            <button v-else class="icon" :title="'Update progress after ' + s.name" :aria-label="'Update progress after ' + s.name"
              :disabled="loading" @click="openDelay(i+1)"><TimerReset/></button>
          </div>
        </article>
        <p class="note mt-5">Travel times, fares and admission costs are estimates. Food and shopping are extra.</p>
      </section>
      <RouteMap :catalog="active.catalog" :stops="plan.stops" :selected="selected" @select="select"/>
    </div>
    <dialog ref="dialog" aria-label="Adjust itinerary">
      <button class="icon close" aria-label="Close" @click="dialog.close()"><X/></button>
      <form v-if="!reply" @submit.prevent="preview">
        <h2>Update your day</h2>
        <p class="sub">We’ll keep completed visits and protect reservations.</p>
        <fieldset :disabled="loading">
          <label>Last completed stop
            <div class="field">
              <select v-model="completed">
                <option v-if="plan.completed === 0" :value="0">Still at Grand Central</option>
                <option v-for="(s,i) in plan.stops" :key="s.place_id" :value="i+1" :disabled="i+1 < plan.completed">
                  {{ clock(s.end_minute) }} · {{ s.name }}
                </option>
              </select>
            </div>
          </label>
          <div class="grid grid-cols-2 gap-3">
            <label>Extra minutes<div class="field"><input type="number" min="0" max="1440" required v-model.number="delay"></div></label>
            <label>Spent so far ($)<div class="field"><input type="number" min="0" step="0.01" placeholder="Use estimate" v-model.number="spending"></div></label>
          </div>
          <p role="alert" v-if="problem">{{ problem }}</p>
          <button class="primary w-full mt-6" :disabled="loading">
            <LoaderCircle v-if="loading" class="animate-spin"/> Preview changes <ArrowRight/>
          </button>
        </fieldset>
      </form>
      <template v-else>
        <h2>Proposed changes</h2>
        <p class="sub">Resume at {{ clock(reply.resume_minute) }} · {{ completed }} completed</p>
        <p v-if="reply.reasons.length" class="note">Original route · {{ reply.reasons[0] }}</p>
        <div class="updates">
          <div v-for="u in updates" :key="u.name"><strong>{{ u.name }}</strong><span>{{ u.text }}</span></div>
          <p v-if="!updates.length">Your remaining visits still fit at their scheduled times.</p>
          <div><strong>Estimated total</strong><span>{{ money(plan.total_cents) }} → {{ money(reply.preview.total_cents) }}</span></div>
        </div>
        <div class="flex gap-3">
          <button class="secondary grow" @click="dialog.close()">Keep original</button>
          <button class="primary grow" @click="apply"><Check/>Apply changes</button>
        </div>
      </template>
    </dialog>
  </main>
</template>
