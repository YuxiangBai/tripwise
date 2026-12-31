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

function sample() {
  return {
    origin_id: 'grand-central', on: '2027-01-14', start_minute: 540, end_minute: 1080, budget_cents: 12000,
    allowed_modes: ['walk', 'subway', 'taxi'], style: 'balanced',
    ratings: { museums: 5, nature: 4, history: 4, architecture: 3,
      landmarks: 3, food: 3, entertainment: 2, shopping: 1 },
    excluded: [], days: [{ must_visit: ['bryant'], reservation: { place_id: 'moma', start_minute: 900 } }]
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

export const loadPlaces = (dates, catalog = 'nyc', ferry = false, originId = '') =>
  Promise.all(dates.map(on => request('places?on=' + on + '&catalog=' + catalog + '&ferry=' + ferry +
    (originId ? '&origin_id=' + encodeURIComponent(originId) : ''))))

export async function request(path, body, method = body === undefined ? 'GET' : 'POST') {
  const response = await fetch('/api/' + path, {
    method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    const error = data.detail
    if (error?.reasons) throw new Error(error.place + ' — ' + error.reasons[0])
    if (Array.isArray(error)) throw new Error(error[0].msg.replace('Value error, ', ''))
    throw new Error(error || 'Could not reach the planner. Check that FastAPI is running.')
  }
  return data
}

export const useTrip = defineStore('trip', {
  state: () => ({
    step: 0, draft: { ...sample(), origin_id: '', days: [{ reservation: null, must_visit: [] }] },
    active: null, busy: false, error: ''
  }),
  getters: {
    itineraryPath: state => state.active?.saved ? '/itinerary/' + state.active.saved.id : '/itinerary',
    unsaved: state => !!state.active && state.active.plan.id !== state.active.savedPlanId
  },
  actions: {
    async openSaved(id) {
      const { saved, settings, catalogs, plan } = await request('saved-trips/' + encodeURIComponent(id))
      settings.origin_id ??= catalogs[0].origin.id
      this.active = { plan, original: plan, settings, catalogs, saved,
        index: saved.selected_day - 1, savedPlanId: plan.id }
      this.draft = JSON.parse(JSON.stringify(settings))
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
    async generate(demo = false, catalogs = null) {
      if (this.busy) return
      this.busy = true
      this.error = ''
      try {
        const settings = demo ? sample() : JSON.parse(JSON.stringify(this.draft))
        const catalog = demo ? 'midtown' : 'nyc'
        const places = catalogs ?? await loadPlaces(tripDates(settings), catalog, settings.allowed_modes.includes("ferry"), settings.origin_id)
        const plan = await request('trips', { ...settings, catalog })
        const saved = demo ? null : this.active?.saved
        this.active = { plan, original: plan, settings, catalogs: places, index: 0, saved }
        this.draft = JSON.parse(JSON.stringify(settings))
        this.step = 0
        return true
      } catch (e) {
        this.error = e.message
        return false
      } finally { this.busy = false }
    }
  }
})
