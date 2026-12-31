import test from 'node:test'
import assert from 'node:assert/strict'
import { request } from '../src/request.js'

test('field errors name the day, explain each fix and omit repeated validator details', async t => {
  const detail = [
    { loc: ['body', 'days', 1, 'reservations', 0, 'start_minute'], type: 'int_type', msg: 'Input should be a valid integer' },
    { loc: ['body', 'days', 1, 'lunch_minutes'], type: 'literal_error' },
    { loc: ['body'], type: 'value_error', msg: 'Value error, Choose at least one interest or required place.' }
  ]
  t.mock.method(globalThis, 'fetch', async () => Response.json({ detail: [...detail, detail[0]] }, { status: 422 }))
  await assert.rejects(request('trips', {}), { message: 'Day 2 · Enter a valid start time.\nDay 2 · Choose a lunch break of 30, 45, or 60 minutes, or turn it off.\nChoose at least one interest or required place.' })
})

test('conflicts keep the place and the specific scheduling reason', async t => {
  const detail = { place: 'Day 2 · Museum', reasons: ['Overlaps dinner by 15 minutes. Check both booking times.'] }
  t.mock.method(globalThis, 'fetch', async () => Response.json({ detail }, { status: 409 }))
  await assert.rejects(request('trips', {}), /Day 2 · Museum · Overlaps dinner by 15 minutes/)
})

test('unreachable planner, failed saves, invalid responses and successful deletes', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => { throw new TypeError('Failed to fetch') })
  await assert.rejects(request('places'), /Check your connection/)
  await assert.rejects(request('saved-trips', {}), /check My trips before trying again/)
  fetch.mock.mockImplementation(async () => new Response('<html>Bad gateway</html>', { status: 502 }))
  await assert.rejects(request('trips'), /try again in a moment/)
  fetch.mock.mockImplementation(async () => new Response('bad json'))
  await assert.rejects(request('saved-trips'), /try again in a moment/)
  fetch.mock.mockImplementation(async () => new Response(null, { status: 204 }))
  assert.equal(await request('saved-trips/test', undefined, 'DELETE'), undefined)
})

test('saved trip conflicts, expired plans, unavailable addresses and rate limits offer recovery', async t => {
  const fetch = t.mock.method(globalThis, 'fetch')
  for (const [status, path, detail] of [
    [409, 'saved-trips/test', 'This trip changed in another window. Reopen it or save a copy.'],
    [404, 'trips/test/catalogs', 'Plan expired. Reopen it from My trips or generate a new itinerary.'],
    [503, 'places', 'Address search is unavailable. Choose a location from the TripWise list to continue.']
  ]) {
    fetch.mock.mockImplementation(async () => Response.json({ detail }, { status }))
    await assert.rejects(request(path), { message: detail })
  }
  fetch.mock.mockImplementation(async () => new Response(null, { status: 429 }))
  await assert.rejects(request('places'), /Wait a moment and try again/)
})
