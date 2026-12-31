<script setup>
import { computed, ref } from 'vue'
import LocalRouteMap from './LocalRouteMap.vue'
import GoogleRouteMap from './GoogleRouteMap.vue'
const props = defineProps({ catalog: Object, stops: Array })
defineOptions({ inheritAttrs: false })
const failed = ref(false)
const needsGoogle = computed(() => props.catalog.origin.id.startsWith('google:') ||
  props.catalog.places.some(p => p.id.startsWith('booking:')) || props.stops?.some(s => s.travel_source === 'google'))
</script>

<template>
  <section v-if="catalog.locations_unavailable || (needsGoogle && failed)" class="map-frame p-5" aria-label="Trip locations">
    <p role="status">The map is unavailable. You can still see your locations below.</p>
    <p class="label mt-2">Start · {{ catalog.origin.name }}</p>
    <ol class="mt-2 overflow-auto" style="max-height: 50vh">
      <li v-for="p in (stops ?? catalog.places)" :key="p.place_id ?? p.id">{{ p.name }}</li>
    </ol>
    <button v-if="!catalog.locations_unavailable" type="button" class="link" @click="failed = false">Show Google map</button>
  </section>
  <component v-else :is="needsGoogle ? GoogleRouteMap : LocalRouteMap" :catalog="catalog" :stops="stops"
    v-bind="$attrs" @unavailable="failed = true"/>
</template>
