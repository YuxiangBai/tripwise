import { request } from './request'
export { request }
import { defineStore } from 'pinia'

export const bookingsFor = day => day?.reservations ?? (day?.reservation ? [day.reservation] : [])
export function setBookings(day, bookings) {
  delete day.reservation
  day.reservations = bookings
}
export const mustSees = day => Array.isArray(day?.must_visit) ? day.must_visit : day?.must_visit ? [day.must_visit] : []

export const money = cents => '$' + (cents / 100).toFixed(cents % 100 ? 2 : 0)
export function admission(place) {
  if (place.admission_cents == null) return 'Check price'
  if (!place.admission_cents) return 'Free'
  const prefix = { from: 'From ', suggested: 'Suggested ', estimate: 'Est. ' }
  return (prefix[place.price_kind] ?? '') + money(place.admission_cents)
}

export const clock = minute =>
  String(Math.floor(minute / 60)).padStart(2, '0') + ':' + String(minute % 60).padStart(2, '0')
export function minutes(time) {
  if (!time) return null
  const [h, m] = time.split(':').map(Number)
  return 60 * h + m
}
export const styles = {
  balanced: ['Balanced', 'Mix cost, time and interests'],
  explorer: ['Explorer', 'See more favorite places'],
  budget: ['Budget', 'Spend less on visits and rides'],
  relaxed: ['Relaxed', 'Walk less and leave extra time'],
  efficient: ['Time efficient', 'Reduce travel and waiting']
}
export const prettyDate = date => new Date(date + 'T12:00:00').toLocaleDateString('en-US',
  { weekday: 'short', month: 'long', day: 'numeric', year: 'numeric' })

function today() {
  const now = new Date()
  return [now.getFullYear(), String(now.getMonth() + 1).padStart(2, '0'),
    String(now.getDate()).padStart(2, '0')].join('-')
}

function newDraft() {
  return {
    origin_id: '', on: today(), start_minute: 540, end_minute: 1080, budget_cents: 12000,
    allowed_modes: ['walk', 'subway', 'taxi'], style: 'balanced',
    ratings: { museums: 5, nature: 4, history: 4, architecture: 3,
      landmarks: 3, food: 3, entertainment: 2, shopping: 1 },
    excluded: [], days: [{ must_visit: [], reservation: null }]
  }
}

function sample() {
  return {
    ...newDraft(), origin_id: 'grand-central', on: '2027-01-12',
    flexible_must: ['market', 'bryant', 'paley'],
    days: [{ lunch_minutes: 45 }, { reservation: { place_id: 'moma', start_minute: 900, end_minute: 1005 } }]
  }
}

export function tripDates({ on, days }) {
  if (!on || on.length !== 10) return []
  // Add calendar dates independently of the browser's timezone and daylight saving.
  const date = new Date(on + 'T00:00:00Z')
  return days.map(() => {
    const value = date.toISOString().slice(0, 10)
    date.setUTCDate(date.getUTCDate() + 1)
    return value
  })
}

export const loadPlaces = (dates, catalog = 'nyc', ferry = false, originId = '', days = []) =>
  Promise.all(dates.map((on, i) => request('places?on=' + on + '&catalog=' + catalog + '&ferry=' + ferry +
    ((days[i]?.start_location || originId) ? '&origin_id=' + encodeURIComponent(days[i]?.start_location || originId) : ''))))

export const useTrip = defineStore('trip', {
  state: () => ({
    step: 0, draftDay: 0, recovered: false, recoveryError: '', draft: newDraft(),
    active: null, viewed: null, busy: false, error: ''
  }),
  getters: {
    itineraryPath: state => state.active?.saved ? '/itinerary/' + state.active.saved.id : '/itinerary',
    plannerPath: state => state.active?.saved ? '/plan/' + state.active.saved.id + '/edit' : '/plan',
    draftChanged: state => JSON.stringify(state.draft) !== JSON.stringify(state.active?.settings ?? newDraft()),
    unsaved: state => !!state.active && state.active.plan.id !== state.active.savedPlanId
  },
  actions: {
    confirmReplace() {
      return !(this.unsaved || this.draftChanged) || window.confirm('Start a different plan and discard your unsaved changes?')
    },
    async readSaved(id) {
      const { saved, settings, catalogs, plan } = await request('saved-trips/' + encodeURIComponent(id))
      settings.origin_id ??= catalogs[0].origin.id
      return { plan, original: plan, settings, catalogs, saved,
        index: saved.selected_day - 1, savedPlanId: plan.id }
    },
    beginSavedEdit(snapshot) {
      this.active = JSON.parse(JSON.stringify(snapshot))
      this.draft = JSON.parse(JSON.stringify(snapshot.settings))
      this.draftDay = 0
      this.step = 0
      this.error = ''
    },
    async save(name, copy) {
      const active = this.active
      const target = copy ? null : active.saved
      const body = { name: name.trim(), plan_id: active.plan.id, selected_day: active.index + 1 }
      const saved = target
        ? await request('saved-trips/' + target.id, { ...body, revision: target.revision }, 'PUT')
        : await request('saved-trips', body)
      active.saved = saved
      active.savedPlanId = body.plan_id
      active.original = active.plan
    },
    async generate(demo = false, catalogs = null, editId = null) {
      if (this.busy) return
      this.busy = true
      this.error = ''
      try {
        const settings = demo ? sample() : JSON.parse(JSON.stringify(this.draft))
        const catalog = demo ? 'midtown' : 'nyc'
        const places = catalogs ?? await loadPlaces(tripDates(settings), catalog, settings.allowed_modes.includes("ferry"), settings.origin_id, settings.days)
        const plan = await request('trips', { ...settings, catalog })
        const saved = editId && this.active?.saved?.id === editId ? this.active.saved : null
        this.active = { plan, original: plan, settings, catalogs: places, index: 0, saved }
        this.draft = JSON.parse(JSON.stringify(settings))
        this.draftDay = 0
        this.step = 0
        return true
      } catch (e) {
        this.error = e.message
        return false
      } finally { this.busy = false }
    }
  }
})
