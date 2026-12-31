<script setup>
import { nextTick, onMounted, onBeforeUnmount, ref } from 'vue'
import { MapPin } from 'lucide-vue-next'
import { loadGoogleMaps } from './googleMaps'
const props = defineProps({
  name: String,
  label: { type: String, default: 'Daily starting location' }
})
const emit = defineEmits(['select'])
const host = ref()
const error = ref('')
async function search() {
  error.value = ''
  try {
    const maps = await loadGoogleMaps()
    const { PlaceAutocompleteElement } = await maps.importLibrary('places')
    if (!host.value) return
    const input = new PlaceAutocompleteElement({
      includedRegionCodes: ['us'],
      locationRestriction: { north: 40.92, south: 40.49, east: -73.70, west: -74.26 }
    })
    input.setAttribute('aria-label', 'Search for an NYC hotel, address or landmark')
    input.addEventListener('gmp-select', e => emit('select', 'google:' + e.placePrediction.placeId))
    input.addEventListener('gmp-error', () => { error.value = 'Google address search is unavailable. Check the key or quota and retry.' })
    host.value.replaceChildren(input)
  } catch (e) { error.value = e.message }
}
async function changeLocation() {
  emit('select', '')
  await nextTick()
  host.value?.firstElementChild?.focus()
}
function unavailable() { error.value = 'Google address search is unavailable. Choose a built-in location or retry.' }
onMounted(() => { window.addEventListener('tripwise-maps-error', unavailable); search() })
onBeforeUnmount(() => window.removeEventListener('tripwise-maps-error', unavailable))
</script>
<template>
  <div class="origin-card" role="group" :aria-label="label">
    <div class="origin-heading">
      <span class="origin-pin"><MapPin :size="21" aria-hidden="true"/></span>
      <div>
        <p class="label">{{ label }}</p>
        <strong v-if="props.name" class="origin-name">{{ props.name }}</strong>
      </div>
    </div>
    <div v-if="props.name" class="origin-actions">
      <small>Google Maps</small>
      <button type="button" @click="changeLocation">Change location</button>
    </div>
    <div v-show="!props.name" ref="host" class="origin-search" @keydown.enter.stop></div>
    <p v-if="error" role="alert">{{ error }} <button type="button" @click="search">Retry</button></p>
  </div>
</template>

<style scoped>
.origin-card { padding: 16px; border: 1px solid #91bcb0; border-left: 4px solid var(--teal); border-radius: 14px; background: #edf6f1; }
.origin-heading { display: grid; grid-template-columns: auto minmax(0, 1fr); align-items: start; gap: 12px; }
.origin-pin { display: grid; place-items: center; width: 34px; height: 34px; border-radius: 50%; color: white; background: var(--teal); }
.origin-heading .label { color: #305950; line-height: 34px; }
.origin-name { display: block; font-size: 19px; line-height: 1.3; overflow-wrap: anywhere; }
.origin-actions { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; margin-top: 14px; }
.origin-actions small { color: #475d56; }
.origin-actions button { background: white; border: 1px solid #86aca1; border-radius: 8px; color: #005c50; font-weight: 650; padding: 8px 12px; min-height: 40px; }
.origin-search { margin-top: 12px; }
</style>
