<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, Bookmark, CalendarDays, MapPin, Plus, Trash2, X } from 'lucide-vue-next'
import { money, request, useTrip } from './trip'

const router = useRouter()
const trip = useTrip()
const rows = ref([])
const error = ref(trip.error)
const loading = ref(true)
const busy = ref(false)
const confirmDelete = ref()
const target = ref(null)
const deleteError = ref('')
const dates = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
const dateRange = row => dates.formatRange(new Date(row.start_date + 'T12:00:00'), new Date(row.end_date + 'T12:00:00'))

async function load() {
  loading.value = true
  try { rows.value = await request('saved-trips') }
  catch (e) { error.value = e.message }
  finally { loading.value = false }
}
onMounted(() => {
  trip.error = ''
  load()
})

function mayLeave() {
  return !trip.unsaved || window.confirm('Discard your unsaved itinerary changes? You can cancel and return to My itinerary to save first.')
}
function startNew() {
  if (!mayLeave()) return
  trip.$reset()
  router.push('/plan')
}
async function open(row) {
  if (busy.value || !mayLeave()) return
  busy.value = true
  error.value = ''
  try {
    await trip.openSaved(row.id)
    await router.push(trip.itineraryPath)
  } catch (e) { error.value = e.message }
  finally { busy.value = false }
}
function askDelete(row) {
  target.value = row
  deleteError.value = ''
  confirmDelete.value.showModal()
}
async function remove() {
  const row = target.value
  busy.value = true
  try {
    await request('saved-trips/' + row.id + '?revision=' + row.revision, undefined, 'DELETE')
    rows.value = rows.value.filter(item => item.id !== row.id)
    if (trip.active?.saved?.id === row.id) {
      trip.active.saved = null
      trip.active.savedPlanId = null
    }
    confirmDelete.value.close()
  } catch (e) { deleteError.value = e.message }
  finally { busy.value = false }
}
</script>

<template>
  <main class="shell library">
    <div class="library-heading flex flex-wrap items-center justify-between gap-4">
      <div>
        <div class="eyebrow">New York City</div>
        <h2>My trips</h2>
      </div>
      <button class="primary" :disabled="busy || trip.busy" @click="startNew"><Plus/>New trip</button>
    </div>
    <p v-if="loading" role="status" class="note">Loading saved trips…</p>
    <p v-if="error" role="alert">{{ error }} <button class="link" @click="error = ''; load()">Refresh trip list</button></p>
    <section v-if="!loading && !error && !rows.length" class="empty-library">
      <Bookmark/>
      <h2>No saved trips yet</h2>
      <p>Choose Save trip on your itinerary to keep your route, reservations and progress here.</p>
      <RouterLink class="secondary" :to="trip.active ? trip.itineraryPath : '/plan'">
        {{ trip.active ? 'View itinerary' : 'Plan a trip' }}<ArrowRight/>
      </RouterLink>
    </section>
    <template v-if="rows.length">
      <p class="sub">Saved on this computer · Most recently updated first</p>
      <ul class="trip-list">
        <li v-for="row in rows" :key="row.id">
          <button class="open-trip" :disabled="busy || trip.busy" @click="open(row)" :aria-label="'Open ' + row.name">
            <div class="list-date">
              <strong>{{ row.name }}</strong>
              <span><CalendarDays/>{{ dateRange(row) }}</span>
            </div>
            <div class="list-progress">
              <span><MapPin/>{{ row.completed }} of {{ row.stops }} stops completed</span>
              <progress :max="row.stops || 1" :value="row.completed" aria-label="Visit progress"></progress>
            </div>
            <div class="list-estimate"><strong>{{ money(row.total_cents) }}</strong><span>Estimated total</span></div>
            <ArrowRight/>
          </button>
          <button class="icon delete-trip" :disabled="busy" :aria-label="'Delete ' + row.name" @click="askDelete(row)"><Trash2/></button>
        </li>
      </ul>
    </template>
    <dialog ref="confirmDelete" aria-labelledby="delete-title" @cancel="busy && $event.preventDefault()">
      <button class="icon close" aria-label="Close" :disabled="busy" @click="confirmDelete.close()"><X/></button>
      <h2 id="delete-title">Delete trip?</h2>
      <p class="sub">This permanently removes “{{ target?.name }}” and its saved progress from My trips.</p>
      <p role="alert" v-if="deleteError">{{ deleteError }}
        <button type="button" class="link" @click="confirmDelete.close(); error = ''; load()">Refresh My trips</button>
      </p>
      <div class="flex gap-3 mt-5">
        <button class="secondary grow" :disabled="busy" @click="confirmDelete.close()">Cancel</button>
        <button class="primary danger grow" :disabled="busy" @click="remove">Delete trip</button>
      </div>
    </dialog>
  </main>
</template>
