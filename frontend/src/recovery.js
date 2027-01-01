import { request } from './trip'

const key = 'tripwise.working-trip.v1'

function snapshot(itinerary) {
  if (!itinerary) return null
  // Rebuild catalogs separately so the browser copy doesn't store Google coordinates.
  const { catalogs, ...data } = itinerary
  return data
}

function workspace(trip) {
  const { draft, draftDay, step } = trip
  return { draft, draftDay, step, active: snapshot(trip.active), viewed: snapshot(trip.viewed) }
}

function read(storage) {
  try {
    const data = JSON.parse(window[storage].getItem(key))
    if (!data?.draft?.days?.length || !Array.isArray(data.draft.allowed_modes) || !data.draft.ratings ||
        !Number.isInteger(data.step) || data.step < 0 || data.step > 2) return null
    if (data.active && (!data.active.plan?.days?.length || !data.active.original?.days?.length ||
        !data.active.settings?.days?.length || !data.active.plan.days[data.active.index])) return null
    return data
  } catch { return null }
}

export function enableRecovery(trip) {
  const initial = JSON.stringify(workspace(trip))
  // An existing tab keeps its own edits. A newly opened tab can resume the latest workspace.
  const data = read('sessionStorage') ?? read('localStorage')
  if (data) {
    trip.$patch({ draft: data.draft, draftDay: data.draft.days[data.draftDay] ? data.draftDay : 0,
      step: data.step, active: data.active, viewed: data.viewed?.plan?.days?.length ? data.viewed : null, recovered: true })
  }
  let previous = JSON.stringify(workspace(trip))
  function persist() {
    const serialized = JSON.stringify(workspace(trip))
    if (serialized === previous) return
    let written = false
    for (const name of ['sessionStorage', 'localStorage']) {
      try {
        if (serialized === initial) window[name].removeItem(key)
        else window[name].setItem(key, serialized)
        written = true
      } catch { /* The other storage may still be available. */ }
    }
    previous = serialized
    trip.recoveryError = written ? '' : 'This browser couldn’t keep a copy of your changes. Use Save trip on your itinerary before closing this tab.'
  }
  trip.$subscribe(persist, { detached: true })
  window.addEventListener('pagehide', persist)
}

export async function restoreCatalogs(active) {
  if (active.catalogs) return
  try {
    active.catalogs = await request('trips/' + active.plan.id + '/catalogs')
  } catch {
    // Keep the timeline readable even if the server or its working snapshot is unavailable.
    active.catalogs = active.plan.days.map((day, i) => ({
      origin: { id: active.settings.days[i]?.start_location || active.settings.origin_id, name: 'Trip starting point' },
      places: day.stops.map(s => ({ id: s.place_id, name: s.name, admission_cents: s.admission_cents })),
      locations_unavailable: true, working_copy_only: true
    }))
  }
}
