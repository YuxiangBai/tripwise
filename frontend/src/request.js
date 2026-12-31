const fields = {
  origin_id: 'Choose a trip starting point.', start_location: 'Choose a starting point for this day.',
  on: 'Choose a valid trip start date.', days: 'Choose a trip length from one to five days.',
  start_minute: 'Enter a valid start time.', end_minute: 'Enter a valid end time.',
  finish_override: 'Choose a finish time for this day.', lunch_minutes: 'Choose a lunch break of 30, 45, or 60 minutes, or turn it off.',
  budget_cents: 'Enter a trip budget of $0 or more.', cost_cents: 'Enter a booking cost of $0 or more.',
  spent_cents: 'Enter $0 or more for spending so far.', ratings: 'Choose an interest rating from 0 to 5.',
  place_id: 'Select a place from the list or search for it again.', allowed_modes: 'Select at least one way to get around.',
  completed: 'Select your last completed stop.', delay_minutes: 'Enter a delay from 0 to 1,440 minutes.',
  name: 'Give your trip a name between 1 and 80 characters.', style: 'Choose a travel style from the list.',
  selected_day: 'Select a day in this trip.'
}

function validationMessage(issue) {
  const path = Array.isArray(issue?.loc) ? issue.loc : []
  const day = path.indexOf('days')
  const prefix = day >= 0 && Number.isInteger(path[day + 1]) ? 'Day ' + (path[day + 1] + 1) + ' · ' : ''
  const field = path.findLast(part => Object.hasOwn(fields, part))
  const message = issue?.type === 'value_error' && issue.msg?.startsWith('Value error, ')
    ? issue.msg.slice(13) : fields[field]
  return prefix + (message || 'Review your selections and try again.')
}

function fallback(path, method) {
  if (path.startsWith('saved-trips') && method !== 'GET') {
    return 'TripWise couldn’t confirm the change. Check My trips before trying again.'
  }
  return 'TripWise couldn’t finish this request. Please try again in a moment.'
}

export async function request(path, body, method = body === undefined ? 'GET' : 'POST') {
  let response
  try {
    response = await fetch('/api/' + path, {
      method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    })
  } catch {
    const action = path.startsWith('saved-trips') && method !== 'GET'
      ? 'Reconnect and check My trips before trying again.' : 'Check your connection and try again.'
    throw new Error('TripWise couldn’t connect. ' + action)
  }
  if (response.ok && response.status === 204) return
  const data = await response.json().catch(() => null)
  if (response.ok && data !== null) return data
  const detail = data?.detail
  if (response.status === 422 && Array.isArray(detail)) {
    throw new Error([...new Set(detail.map(validationMessage))].join('\n') || 'Review your selections and try again.')
  }
  if (response.status === 409 && Array.isArray(detail?.reasons) && detail.reasons.length) {
    throw new Error([detail.place, detail.reasons[0]].filter(Boolean).join(' · '))
  }
  if (response.status === 429) throw new Error('TripWise received too many requests at once. Wait a moment and try again.')
  if ([404, 409, 422, 503].includes(response.status) && typeof detail === 'string' && detail !== 'Not Found') {
    throw new Error(detail)
  }
  throw new Error(fallback(path, method))
}
