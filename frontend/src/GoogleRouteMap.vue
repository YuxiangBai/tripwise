<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { loadGoogleMaps } from './googleMaps'
const props = defineProps({ catalog: Object, stops: Array, selected: String, must: { type: Array, default: () => [] },
  excluded: { type: Array, default: () => [] } })
const emit = defineEmits(['select'])
const host = ref()
const error = ref('')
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
  error.value = ''
  try {
    maps = await loadGoogleMaps()
    const { Map } = await maps.importLibrary('maps')
    Marker = (await maps.importLibrary('marker')).AdvancedMarkerElement
    if (!host.value) return
    map = new Map(host.value, { center: { lat: 40.75, lng: -73.98 }, zoom: 12,
      mapId: 'DEMO_MAP_ID', mapTypeControl: false, streetViewControl: false })
    draw()
  } catch (e) { error.value = e.message }
}
onMounted(init)
watch(() => [props.catalog, props.stops, props.selected, props.must, props.excluded], draw)
onBeforeUnmount(clear)
</script>
<template>
  <section class="map-frame" aria-label="New York City map">
    <div class="map" ref="host"></div>
    <button v-if="error" class="icon fit" type="button" @click="init">{{ error }} Retry</button>
    <button v-else class="icon fit" type="button" @click="fit" aria-label="Fit all stops">↔</button>
  </section>
</template>
<style>
.google-pin { background: #007769; border: 2px solid white; border-radius: 50%; color: white; padding: 3px 7px; font-weight: bold; }
.google-pin.muted { background: #64736e; }
.google-pin.active { outline: 3px solid #da9129; }
</style>
