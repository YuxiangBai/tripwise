<script setup>
import { ref } from 'vue'
import { ArrowRight, ChevronLeft, ChevronRight, MapPin } from 'lucide-vue-next'

const views = [
  { src: '/east-river.jpg', label: 'Williamsburg Bridge, East River', position: '56% 50%' },
  { src: '/midtown-sunset.jpg', label: 'Midtown skyline, Manhattan', position: '52% 47%' }
]
const selected = ref(0)
function changeView(direction) {
  selected.value = (selected.value + direction + views.length) % views.length
}
</script>

<template>
  <main class="home">
    <section class="city-view" aria-labelledby="home-title">
      <img class="city-photo" :src="views[selected].src" :style="{ objectPosition: views[selected].position }"
        fetchpriority="high" alt="">
      <div class="city-content">
        <div class="hero-copy">
          <h1 id="home-title">Explore NYC<br><em>with TripWise.</em></h1>
          <p>Your must-sees, dinner reservations, and the best way between them. Plan one to five days in New York around what matters to you.</p>
          <RouterLink to="/plan?new=1" class="plan-button">Plan a new trip <ArrowRight aria-hidden="true"/></RouterLink>
        </div>
        <div class="view-controls">
          <span aria-live="polite" aria-atomic="true"><MapPin aria-hidden="true"/>{{ views[selected].label }}</span>
          <div class="view-buttons">
            <button type="button" aria-label="Previous NYC photo" @click="changeView(-1)"><ChevronLeft/></button>
            <button type="button" aria-label="Next NYC photo" @click="changeView(1)"><ChevronRight/></button>
          </div>
        </div>
      </div>
    </section>
  </main>
</template>

<style scoped>
.home { padding: 0 clamp(0px, 1.5vw, 24px) clamp(0px, 1.5vw, 24px); background: #fff; }
.city-view {
  position: relative; isolation: isolate; overflow: hidden; border-radius: 20px;
  color: #fffdf6; background: #173636; min-height: calc(100svh - 100px); display: grid;
}
.city-photo, .city-view::after { position: absolute; inset: 0; width: 100%; height: 100%; z-index: -1; }
.city-photo { object-fit: cover; }
.city-view::after { content: ''; background: linear-gradient(90deg, #061c22d9 0%, #10252b9e 35%, transparent 79%),
  linear-gradient(0deg, #04191ed4 0%, transparent 35%); }
.city-content { width: min(1160px, 88%); margin: auto; min-height: inherit; display: flex; flex-direction: column; }
.hero-copy { margin-block: auto; padding-block: clamp(70px, 11vh, 140px); }
.hero-copy h1 { font-size: clamp(62px, 7.8vw, 120px); font-weight: 510; line-height: .98; letter-spacing: -.06em; margin: 0; }
.hero-copy em { font-family: Georgia, serif; font-weight: 400; color: #ffe1a7; }
.hero-copy p { max-width: 405px; font-size: clamp(16px, 1.35vw, 19px); line-height: 1.55; margin: 24px 0 28px; }
.plan-button { display: inline-flex; align-items: center; gap: 30px; background: #ffe1a7; color: #112e2a;
  min-height: 56px; padding: 0 24px; border-radius: 100px; font-size: 17px; font-weight: 750; }
.plan-button:hover { background: #fff3d8; }
.view-controls { border-top: 1px solid #ffffff63; padding-block: 18px 22px; display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.view-controls span, .view-buttons { display: flex; align-items: center; gap: 9px; }
.view-controls span { font-size: 14px; font-weight: 600; }
.view-buttons button { display: grid; place-items: center; width: 44px; height: 44px; border: 1px solid #ffffff9c; border-radius: 50%; background: #142c3080; }
.view-buttons button:hover { background: #365654; }
@media (max-width: 680px) {
  .home { padding: 0; }
  .city-view { min-height: calc(100svh - 65px); border-radius: 0; }
  .city-view::after { background: linear-gradient(0deg, #051c21ef, #081f26ad 55%, #0a20283b); }
  .hero-copy { margin: auto 0 0; padding-block: 110px 42px; }
  .hero-copy h1 { font-size: clamp(48px, 12.8vw, 78px); }
  .hero-copy p { max-width: 34ch; }
  .view-controls { padding-block: 14px; }
  .view-controls span { font-size: 12px; }
}
</style>
