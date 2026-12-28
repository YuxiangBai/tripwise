<script setup>
import { ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ArrowUpRight, CircleHelp, X, Route, LoaderCircle } from 'lucide-vue-next'
import { useTrip } from './trip'

const trip = useTrip()
const router = useRouter()
const route = useRoute()
const help = ref()
async function demo() {
  if (await trip.generate(true)) router.push('/itinerary')
}
</script>

<template>
  <header class="top">
    <nav class="shell flex items-center justify-between">
      <RouterLink to="/" class="brand flex items-center gap-2">
        <img src="/mark.svg" alt="" width="36" height="36">TripWise
      </RouterLink>
      <div class="flex items-center gap-6">
        <button class="link help" @click="help.showModal()"><CircleHelp/> How it works</button>
        <template v-if="route.path === '/'">
          <RouterLink v-if="trip.active" to="/itinerary" class="secondary"><Route/> My itinerary</RouterLink>
          <button v-else class="secondary" :disabled="trip.busy" @click="demo">
            Try sample trip <LoaderCircle v-if="trip.busy" class="animate-spin"/><ArrowUpRight v-else/>
          </button>
        </template>
        <RouterLink v-else to="/" class="secondary">Edit trip <ArrowUpRight/></RouterLink>
      </div>
    </nav>
  </header>
  <RouterView/>
  <dialog ref="help" aria-label="How it works">
    <button class="icon close" aria-label="Close" @click="help.close()"><X/></button>
    <h2>How it works</h2>
    <ol class="help-list">
      <li>Set a date, hours and budget for one day starting at Grand Central Terminal.</li>
      <li>Rate your interests, choose a pace and mark any must-see places or reservations.</li>
      <li>TripWise checks opening hours and costs, then tries small changes to improve your route.</li>
      <li>Running late? Choose your last completed stop and preview a revised plan before applying it.</li>
    </ol>
    <p class="note">This local demo uses nine Midtown places, regular weekly hours and estimated fares and travel times. Plans last for this session. Check venue hours before traveling.</p>
  </dialog>
</template>
