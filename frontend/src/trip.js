import { defineStore } from 'pinia'

export const money = cents => '$' + (cents / 100).toFixed(cents % 100 ? 2 : 0)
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
    on: '2027-01-14', start_minute: 540, end_minute: 1080, budget_cents: 12000,
    allowed_modes: ['walk', 'subway', 'taxi'], style: 'balanced',
    ratings: { museums: 5, nature: 4, history: 4, architecture: 3,
      landmarks: 3, food: 3, entertainment: 2, shopping: 1 },
    excluded: [], days: [{ must_visit: 'bryant', reservation: { place_id: 'moma', start_minute: 900 } }]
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

export const loadPlaces = dates => Promise.all(dates.map(on => request('places?on=' + on)))

export async function request(path, body) {
  const response = await fetch('/api/' + path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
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
    step: 0, draft: { ...sample(), days: [{ reservation: null, must_visit: null }] },
    active: null, busy: false, error: ''
  }),
  actions: {
    async generate(demo = false, catalogs = null) {
      if (this.busy) return
      this.busy = true
      this.error = ''
      try {
        const settings = demo ? sample() : JSON.parse(JSON.stringify(this.draft))
        const places = catalogs ?? await loadPlaces(tripDates(settings))
        const plan = await request('trips', settings)
        this.active = { plan, original: plan, settings, catalogs: places, index: 0 }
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
