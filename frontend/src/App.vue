<script setup>
import { ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ArrowUpRight, CircleHelp, FlaskConical, X, Route, LoaderCircle, Bookmark } from 'lucide-vue-next'
import { useTrip } from './trip'

const trip = useTrip()
const router = useRouter()
const route = useRoute()
const help = ref()
function startFresh() {
  if (!window.confirm('Start a new trip and discard this working draft?')) return
  trip.$reset()
}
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
        <template v-if="!['itinerary', 'saved-view', 'saved-edit'].includes(route.name)">
          <RouterLink v-if="route.name === 'edit-settings'" :to="trip.itineraryPath + '/edit'" class="secondary">Back to itinerary</RouterLink>
          <RouterLink v-else-if="trip.active" :to="trip.active.saved && (trip.unsaved || trip.draftChanged) ? trip.itineraryPath + '/edit' : trip.itineraryPath" class="secondary"><Route/> {{ trip.active.saved ? (trip.unsaved || trip.draftChanged ? 'Resume edits' : 'View saved trip') : 'My itinerary' }}</RouterLink>
          <RouterLink v-else-if="route.name === 'home' && trip.draftChanged" to="/plan" class="secondary">Resume draft</RouterLink>
          <button v-else-if="route.name === 'planner'" class="secondary" :disabled="trip.busy" @click="demo">
            Try sample trip <LoaderCircle v-if="trip.busy" class="animate-spin"/><ArrowUpRight v-else/>
          </button>
        </template>
        <RouterLink v-else-if="route.name !== 'saved-view'" :to="trip.plannerPath" class="secondary">Edit trip details <ArrowUpRight/></RouterLink>
      </div>
    </nav>
  </header>
  <div v-if="trip.recovered && route.name === 'planner'" class="shell flex items-center gap-3 py-2">
    <span role="status">Your working trip was restored.</span>
    <button type="button" class="link" @click="startFresh">Start new trip</button>
  </div>
  <p v-if="trip.recoveryError" class="shell note" role="status">{{ trip.recoveryError }}</p>
  <RouterView :key="route.path"/>
  <dialog ref="help" aria-label="How it works">
    <button class="icon close" aria-label="Close" @click="help.close()"><X/></button>
    <h2>How it works</h2>
    <ol class="help-list">
      <li>Choose one to five days, daily hours and one trip budget. Choose where each day starts.</li>
      <li>Rate your interests and choose a pace. Star trip-wide must-sees, pin a day if needed, and add timed reservations.</li>
      <li>TripWise reserves money for upcoming commitments, avoids repeat visits and carries unused funds forward.</li>
      <li>Choose Regenerate to try a different route or skip optional stops on one day. Preview the changes before applying them.</li>
      <li>Running late? Choose your last completed stop and preview a revised plan before applying it.</li>
      <li>Use Save trip to name your plan. My trips opens a saved itinerary for viewing. Choose Edit trip to make changes, then save them.</li>
    </ol>
    <p class="note">The NYC catalog includes browse-only places. The sample uses nine Midtown stops. Hours and travel times are estimates. Routes do not account for every water crossing or subway connection. Some dates may have free time. Saved trips stay on this computer. This browser keeps your current draft and applied itinerary changes. Check venue hours before traveling.</p>
  </dialog>
</template>
