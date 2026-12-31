<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { loadGoogleMaps } from './googleMaps'
const props = defineProps({ catalog: Object, stops: Array, selected: String, must: { type: Array, default: () => [] },
  excluded: { type: Array, default: () => [] } })
const emit = defineEmits(['select', 'unavailable'])
const host = ref()
let watchdog
const fail = () => emit('unavailable')
let map, maps, Marker, bounds, line
let markers = []
function clear() {
  for (const marker of markers) {
    maps.event.clearInstanceListeners(marker)
    marker.map = null
  }
  markers = []
  line?.setMap(null)
}
function fit() { if (bounds) map.fitBounds(bounds, 42) }
function draw() {
  if (!map) return
  clear()
  const { origin, places } = props.catalog
  const visits = props.stops ? props.stops.map(s => places.find(p => p.id === s.place_id)) : places
  bounds = new maps.LatLngBounds()
  const path = []
  for (const [i, place] of [origin, ...visits].entries()) {
    const position = { lat: place.lat, lng: place.lon }
    path.push(position)
    bounds.extend(position)
    const pin = document.createElement('span')
    pin.className = 'google-pin'
    pin.textContent = i === 0 ? 'S' : props.stops ? i : props.must.includes(place.id) ? '★' : '•'
    pin.classList.toggle('muted', !!i && (!place.available || props.excluded.includes(place.id)))
    pin.classList.toggle('active', place.id === props.selected)
    const marker = new Marker({ position, map, title: place.name, content: pin,
      zIndex: place.id === props.selected ? 2 : 1 })
    if (i) marker.addListener('click', () => emit('select', place.id))
    markers.push(marker)
  }
  if (props.stops) line = new maps.Polyline({ map, path, strokeColor: '#007769', strokeWeight: 3 })
  fit()
}
async function init() {
  watchdog = setTimeout(fail, 10000)
  try {
    maps = await loadGoogleMaps()
    const { Map } = await maps.importLibrary('maps')
    Marker = (await maps.importLibrary('marker')).AdvancedMarkerElement
    if (!host.value) return
    map = new Map(host.value, { center: { lat: 40.75, lng: -73.98 }, zoom: 12,
      mapId: 'DEMO_MAP_ID', mapTypeControl: false, streetViewControl: false })
    map.addListener('tilesloaded', () => clearTimeout(watchdog))
    draw()
  } catch { fail() }
}
onMounted(() => { window.addEventListener('tripwise-maps-error', fail); init() })
watch(() => [props.catalog, props.stops, props.selected, props.must, props.excluded], draw)
onBeforeUnmount(() => { clearTimeout(watchdog); window.removeEventListener('tripwise-maps-error', fail); clear() })
</script>
<template>
  <section class="map-frame" aria-label="New York City map">
    <div class="map" ref="host"></div>
    <button type="button" class="map-key" @click="fail">Show stop list</button>
    <button class="icon fit" type="button" @click="fit" aria-label="Fit all stops">↔</button>
  </section>
</template>
<style>
.google-pin { background: #007769; border: 2px solid white; border-radius: 50%; color: white; padding: 3px 7px; font-weight: bold; }
.google-pin.muted { background: #64736e; }
.google-pin.active { outline: 3px solid #da9129; }
</style>
