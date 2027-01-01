import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHashHistory } from 'vue-router'
import '@fontsource-variable/dm-sans'
import '@fontsource-variable/fraunces'
import 'leaflet/dist/leaflet.css'
import './style.css'
import App from './App.vue'
import Home from './Home.vue'
import Planner from './Planner.vue'
import Itinerary from './Itinerary.vue'
import AlgorithmLab from './AlgorithmLab.vue'
import MyTrips from './MyTrips.vue'
import { useTrip } from './trip'
import { enableRecovery, restoreCatalogs } from './recovery'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', name: 'home', component: Home },
    { path: '/plan', name: 'planner', component: Planner },
    { path: '/plan/:savedId/edit', name: 'edit-settings', component: Planner },
    { path: '/itinerary', name: 'itinerary', component: Itinerary },
    { path: '/itinerary/:savedId', name: 'saved-view', component: Itinerary },
    { path: '/itinerary/:savedId/edit', name: 'saved-edit', component: Itinerary },
    { path: '/lab', component: AlgorithmLab },
    { path: '/my-trips', component: MyTrips },
    { path: '/:pathMatch(.*)*', redirect: '/' }
  ],
  scrollBehavior: () => ({ top: 0 })
})
const pinia = createPinia()
enableRecovery(useTrip(pinia))
router.beforeEach(async to => {
  const trip = useTrip(pinia)
  const id = to.params.savedId
  if (to.name === 'planner' && (to.query.new === '1' || trip.active?.saved)) {
    if (!trip.confirmReplace()) return false
    trip.$reset()
    if (to.query.new) return { name: 'planner', replace: true }
  }
  if (to.name === 'saved-view') {
    try {
      trip.viewed = await trip.readSaved(id)
    } catch (error) {
      const cached = trip.viewed?.saved?.id === id ? trip.viewed :
        trip.active?.saved?.id === id && !trip.unsaved ? trip.active : null
      if (!cached || !/connect|try again in a moment/i.test(error.message)) {
        trip.error = error.message
        return '/my-trips'
      }
      await restoreCatalogs(cached)
      trip.viewed = JSON.parse(JSON.stringify(cached))
    }
    return
  }
  if (to.name === 'saved-edit' || to.name === 'edit-settings') {
    if (trip.active?.saved?.id !== id || (trip.viewed?.saved.id === id && !trip.unsaved && !trip.draftChanged)) {
      if (!trip.confirmReplace()) return false
      try {
        trip.beginSavedEdit(trip.viewed?.saved.id === id ? trip.viewed : await trip.readSaved(id))
      } catch (error) {
        trip.error = error.message
        return '/my-trips'
      }
    }
    trip.viewed = null
    await restoreCatalogs(trip.active)
    return
  }
  if (to.name === 'itinerary') {
    if (!trip.active) return '/plan'
    if (trip.active.saved) return trip.itineraryPath
    await restoreCatalogs(trip.active)
  }
})
createApp(App).use(pinia).use(router).mount('#app')
