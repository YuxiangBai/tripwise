<script setup>
import L from 'leaflet'
import { onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { Maximize2 } from 'lucide-vue-next'
const props = defineProps({
  catalog: Object, stops: Array, selected: String, must: { type: Array, default: () => [] },
  excluded: { type: Array, default: () => [] }
})
const emit = defineEmits(['select'])
const host = ref()
const failed = ref(false)
let map, observer, layers, bounds
const markers = new Map()
function fit() {
  if (map && bounds) map.fitBounds(bounds, { padding: [42, 50], maxZoom: 16, animate: false })
}
function highlight() {
  for (const [key, marker] of markers) {
    const active = key === props.selected
    marker.getElement()?.classList.toggle('active', active)
    marker.setZIndexOffset(active ? 1000 : 0)
    if (active) {
      map.panInside(marker.getLatLng(), { padding: [45, 45] })
      marker.openTooltip()
    } else marker.closeTooltip()
  }
}
function draw() {
  if (!map) return
  layers.clearLayers()
  markers.clear()
  const { origin, places } = props.catalog
  const points = props.stops ? props.stops.map(s => places.find(p => p.id === s.place_id)) : places
  const coords = [origin, ...points].map(p => [p.lat, p.lon])
  bounds = L.latLngBounds(coords)
  if (props.stops) {
    L.polyline(coords, { color: 'white', weight: 7, opacity: .9 }).addTo(layers)
    L.polyline(coords, { color: '#007769', weight: 4, dashArray: '7 7' }).addTo(layers)
  }
  ;[origin, ...points].forEach((p, i) => {
    const muted = i && (!p.available || props.excluded.includes(p.id))
    const compact = i && !props.stops && !props.must.includes(p.id) && points.length > 15
    const badge = compact ? '' : i ? (props.stops ? String(i) : props.must.includes(p.id) ? '★' : '●') : 'S'
    const icon = L.divIcon({
      className: 'pin' + (muted ? ' muted' : '') + (!i ? ' start' : ''),
      html: badge, iconSize: compact ? [15, 15] : [32, 32]
    })
    const marker = L.marker(coords[i], { icon, title: p.name }).addTo(layers)
    marker.bindTooltip(p.name, { direction: 'top', offset: [0, -16] })
    if (i) marker.on('click', () => emit('select', p.id))
    markers.set(p.id, marker)
  })
  fit()
  highlight()
}
onMounted(() => {
  map = L.map(host.value, { scrollWheelZoom: false, zoomSnap: 0.25, attributionControl: false })
  L.control.attribution({ prefix: false }).addTo(map)
  const tiles = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    maxZoom: 19
  }).addTo(map)
  tiles.once('tileerror', () => { failed.value = true })
  layers = L.layerGroup().addTo(map)
  draw()
  observer = new ResizeObserver(() => { map.invalidateSize(); fit() })
  observer.observe(host.value)
})
watch(() => [props.stops, props.must, props.excluded, props.catalog], draw)
watch(() => props.selected, highlight)
onBeforeUnmount(() => { observer?.disconnect(); map?.remove() })
</script>

<template>
  <section class="map-frame" aria-label="New York City map">
    <div class="map" ref="host"></div>
    <button class="icon fit" aria-label="Fit all stops" @click="fit"><Maximize2/></button>
    <small class="map-key">{{ failed ? 'Part of the map couldn’t load. You can still use the place list. · ' : '' }}S · {{ catalog.origin.name }} {{ stops ? ' · Visit order only' : '' }}</small>
  </section>
</template>
