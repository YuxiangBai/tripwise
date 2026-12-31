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
    { path: '/itinerary/:savedId?', name: 'itinerary', component: Itinerary },
    { path: '/lab', component: AlgorithmLab },
    { path: '/my-trips', component: MyTrips },
    { path: '/:pathMatch(.*)*', redirect: '/' }
  ],
  scrollBehavior: () => ({ top: 0 })
})
const pinia = createPinia()
enableRecovery(useTrip(pinia))
router.beforeEach(async to => {
  if (to.name !== 'itinerary') return
  const trip = useTrip(pinia)
  const id = to.params.savedId
  if (id && trip.active?.saved?.id !== id) {
    if (trip.unsaved && !window.confirm('Discard the unsaved itinerary and open this saved trip?')) return false
    try {
      await trip.openSaved(id)
    } catch (error) {
      trip.error = error.message
      return '/my-trips'
    }
  }
  if (!trip.active) return '/plan'
  if (!id && trip.active.saved) return trip.itineraryPath
  await restoreCatalogs(trip.active)
})
createApp(App).use(pinia).use(router).mount('#app')
