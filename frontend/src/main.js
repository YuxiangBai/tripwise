import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHashHistory } from 'vue-router'
import '@fontsource-variable/dm-sans'
import '@fontsource-variable/fraunces'
import 'leaflet/dist/leaflet.css'
import './style.css'
import App from './App.vue'
import Planner from './Planner.vue'
import Itinerary from './Itinerary.vue'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', component: Planner },
    { path: '/itinerary', component: Itinerary },
    { path: '/:pathMatch(.*)*', redirect: '/' }
  ],
  scrollBehavior: () => ({ top: 0 })
})
createApp(App).use(createPinia()).use(router).mount('#app')
