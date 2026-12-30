<script setup>
import LocalRouteMap from './LocalRouteMap.vue'
import GoogleRouteMap from './GoogleRouteMap.vue'
defineProps({ catalog: Object })
</script>

<template>
  <component :is="(catalog.origin.id.startsWith('google:') || catalog.places.some(p => p.id.startsWith('booking:'))) ? GoogleRouteMap : LocalRouteMap" :catalog="catalog"/>
</template>
