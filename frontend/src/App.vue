<script setup>
import { ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ArrowUpRight, CircleHelp, FlaskConical, X, Route, LoaderCircle, Bookmark } from 'lucide-vue-next'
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
        <RouterLink class="link lab-link" to="/lab" aria-label="Algorithm Lab">
          <FlaskConical/><span><span class="lab-prefix">Algorithm </span>Lab</span>
        </RouterLink>
        <RouterLink class="link library-link" to="/my-trips"><Bookmark/>My trips</RouterLink>
        <template v-if="route.name !== 'itinerary'">
          <RouterLink v-if="trip.active" :to="trip.itineraryPath" class="secondary"><Route/> My itinerary</RouterLink>
          <button v-else-if="route.path === '/'" class="secondary" :disabled="trip.busy" @click="demo">
            Try sample trip <LoaderCircle v-if="trip.busy" class="animate-spin"/><ArrowUpRight v-else/>
          </button>
        </template>
        <RouterLink v-else to="/" class="secondary">Edit trip <ArrowUpRight/></RouterLink>
      </div>
    </nav>
  </header>
  <RouterView :key="route.path"/>
  <dialog ref="help" aria-label="How it works">
    <button class="icon close" aria-label="Close" @click="help.close()"><X/></button>
    <h2>How it works</h2>
    <ol class="help-list">
      <li>Choose one to five days, daily hours and one trip budget. Start each day at Grand Central Terminal.</li>
      <li>Rate your interests and choose a pace. Each day can have one must-see and one reservation.</li>
      <li>TripWise reserves money for upcoming commitments, avoids repeat visits and carries unused funds forward.</li>
      <li>Choose Regenerate to try a different route or skip optional stops on one day. Preview the changes before applying them.</li>
      <li>Running late? Choose your last completed stop and preview a revised plan before applying it.</li>
      <li>Use Save trip to name your plan. Find it in My trips and save again after making changes.</li>
    </ol>
    <p class="note">The NYC catalog includes browse-only places. The sample uses nine Midtown stops. Hours and travel times are estimates. Routes do not account for every water crossing or subway connection. Some dates may have free time. Saved trips stay on this computer. Refreshing discards unsaved edits. Check venue hours before traveling.</p>
  </dialog>
</template>
