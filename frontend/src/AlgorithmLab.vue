<script setup>
import { computed, ref, watch } from 'vue'
import { ChartNoAxesColumn, ChevronDown, LoaderCircle, RotateCw } from 'lucide-vue-next'
import { clock, money, request, styles } from './trip'

const scenario = ref('puzzle')
const style = ref('balanced')
const limit = ref(500)
const busy = ref(false)
const error = ref('')
const data = ref(null)
const largest = computed(() => Math.max(...data.value.rows.map(r => r.score), 1))
const statuses = {
  heuristic: 'Heuristic', optimal: 'Proven optimal', timed_out: 'Time limit reached', infeasible: 'No feasible route'
}
const percent = value => value == null ? '—' : Number(value.toFixed(2)) + '%'
const runtime = ms => ms < 0.01 ? '<0.01 ms' : ms.toFixed(2) + ' ms'

async function run() {
  busy.value = true
  data.value = null
  error.value = ''
  try {
    const params = new URLSearchParams({ scenario: scenario.value, style: style.value, limit_ms: limit.value })
    data.value = await request('lab?' + params)
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
watch([scenario, style, limit], run, { immediate: true })
</script>

<template>
  <main class="shell lab">
    <div class="eyebrow"><ChartNoAxesColumn/> TripWise benchmarks</div>
    <h1>Algorithm Lab</h1>
    <p class="sub">Compare four ways to plan the same day. These examples leave your trips unchanged.</p>
    <fieldset :disabled="busy" class="controls">
      <label>Example
        <span class="field"><select v-model="scenario">
          <option value="puzzle">60-minute puzzle</option>
          <option value="midtown">Midtown afternoon</option>
          <option value="full-day">Full day in Midtown</option>
        </select></span>
      </label>
      <label>Travel style
        <span class="field"><select v-if="scenario !== 'puzzle'" v-model="style">
          <option v-for="([label], key) in styles" :key="key" :value="key">{{ label }}</option>
        </select><select v-else disabled><option>Interest only</option></select></span>
      </label>
      <label>Exact search limit
        <span class="field"><select v-model="limit">
          <option v-for="ms in [1, 50, 500, 2000]" :key="ms" :value="ms">{{ ms }} ms</option>
        </select></span>
      </label>
      <button class="primary" @click="run">
        <LoaderCircle v-if="busy" class="animate-spin"/><RotateCw v-else/>{{ busy ? 'Running' : 'Run again' }}
      </button>
    </fieldset>
    <p class="context" v-if="scenario === 'puzzle'">
      <strong>One hour, no travel.</strong> The gallery earns 5 points in 35 minutes.
      The garden and library each earn 4 in 30 minutes. Which stops would you pick?
    </p>
    <p class="context" v-else>
      <strong>{{ scenario === 'midtown' ? 'Six places · 11:30–17:00 · $65' : 'Nine places · 09:00–18:00 · $120' }}</strong>
      Start at Grand Central Terminal and reach MoMA for a 15:00 reservation.
      <template v-if="scenario === 'full-day'">Bryant Park is required. The larger search may time out.</template>
    </p>

    <p v-if="busy" role="status" class="sub">Comparing routes…</p>
    <p v-else-if="error" role="alert">{{ error }}</p>
    <template v-else-if="data">
      <div class="comparison">
        <div class="lab-metrics headings" aria-hidden="true">
          <span>Algorithm &amp; route</span><span>Score</span><span>Gap</span>
          <span>Runtime</span><span>Travel</span><span>Cost</span>
        </div>
        <article v-for="row in data.rows" :key="row.name">
          <div class="lab-metrics">
            <h3>{{ row.name }} <small :class="row.status">{{ statuses[row.status] }}</small></h3>
            <div class="score"><span class="caption">Score</span>{{ row.score ?? '—' }}
              <div v-if="row.score != null" class="track"><div :style="{ width: Math.max(0, row.score) / largest * 100 + '%' }"/></div>
            </div>
            <div><span class="caption">Gap</span>{{ percent(row.gap_percent) }}</div>
            <div><span class="caption">Runtime</span>{{ runtime(row.runtime_ms) }}</div>
            <div><span class="caption">Travel</span>{{ row.travel_minutes == null ? '—' : row.travel_minutes + ' min' }}</div>
            <div><span class="caption">Cost</span>{{ row.total_cents == null ? '—' : money(row.total_cents) }}</div>
          </div>
          <details v-if="row.route.length">
            <summary><ChevronDown/>{{ row.route.map(leg => leg.name).join(' → ') }}</summary>
            <ol>
              <li v-for="leg in row.route" :key="leg.name">
                <b>{{ clock(leg.start_minute) }}–{{ clock(leg.end_minute) }}</b> {{ leg.name }}
                <span v-if="scenario !== 'puzzle'"> · {{ leg.mode }} to get here</span>
              </li>
            </ol>
          </details>
          <p v-else-if="row.status === 'timed_out'" class="note">The search ran out of time before finding a complete route. Choose a longer search limit and run it again.</p>
        </article>
      </div>

      <section class="reading" aria-label="How to read these results">
        <div>
          <h3 v-if="data.optimum != null">Best possible score · {{ data.optimum }}</h3>
          <h3 v-else>No proven optimum</h3>
          <p v-if="scenario === 'puzzle'">Greedy chooses the highest points per minute and leaves 25 minutes unused.
            Local search trades the gallery for two visits that fill the hour.</p>
          <p v-else>Optional visits earn interest points. Your style sets the penalties for cost, travel, walking and waiting.
            Required visits must fit and earn no extra points.</p>
          <p>Gap shows how far a score falls below a proven positive optimum, as a percentage of that optimum.
            A timed-out search shows its best route so far and shows a dash for the gap.</p>
        </div>
        <div>
          <h3>How much did we search?</h3>
          <p>Backtracking examined <b>{{ data.rows[2].explored.toLocaleString() }}</b> partial or complete routes.
            Branch and bound examined <b>{{ data.rows[3].explored.toLocaleString() }}</b> and stopped exploring
            <b>{{ data.rows[3].pruned.toLocaleString() }}</b> branches that couldn’t improve the answer.</p>
          <p v-if="data.rows[2].status === 'optimal' && data.rows[3].status === 'optimal'
            && data.rows[3].explored < data.rows[2].explored">
            Both proved the same score. Branch and bound examined
            <b>{{ percent(100 * (1 - data.rows[3].explored / data.rows[2].explored)) }} fewer routes.</b>
          </p>
          <p>Each runtime measures one server run. Local search includes the greedy start. Times vary between runs.</p>
        </div>
      </section>
    </template>
  </main>
</template>

<style scoped>
.lab { padding: 38px 0 56px; }
.eyebrow, .score, .optimal { color: var(--teal); }
h1 { font-size: clamp(38px, 4vw, 54px); }
.controls { display: grid; grid-template-columns: 1.25fr 1fr 1fr auto; gap: 16px; align-items: end; }
.controls label { margin: 0; }
.controls button { min-height: 51px; min-width: 145px; }
.context { margin: 22px 0; color: #405451; }
.context strong { color: var(--ink); margin-right: 5px; }
.comparison { background: white; border: 1px solid var(--faint); border-radius: 18px; overflow: hidden; }
.lab-metrics { display: grid; grid-template-columns: 2.15fr 1.6fr .9fr 1fr .85fr .6fr; gap: 20px; align-items: center; font-variant-numeric: tabular-nums; }
.headings, article { padding: 16px 24px; }
.headings, .caption { color: var(--muted); font-size: 13px; font-weight: 600; }
.headings { background: #f1f4ef; padding-block: 12px; }
.caption { display: block; }
@media(min-width: 901px) {
  .caption { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
}
article { border-top: 1px solid var(--faint); }
h3 { font-size: 16px; font-weight: 700; }
small { display: block; font-size: 12px; color: var(--muted); font-weight: 550; }
.timed_out { color: #9a5011; }
.score { font-size: 19px; font-weight: 720; }
.track, .track div { background: var(--soft); border-radius: 6px; height: 6px; }
.track div { background: #19917c; }
summary { display: flex; gap: 6px; align-items: start; color: #48605b; cursor: pointer; font-size: 14px; margin-top: 8px; }
summary::-webkit-details-marker { display: none; }
summary:hover, details[open] summary { color: var(--teal); }
details[open] svg { transform: rotate(180deg); }
ol { padding: 8px 0 0 24px; font-size: 14px; line-height: 1.9; }
ol b { margin-right: 10px; font-variant-numeric: tabular-nums; }
ol span { color: var(--muted); }
.reading { display: grid; grid-template-columns: 1fr 1fr; gap: 40px; padding: 24px 0; }
.reading p { font-size: 14px; line-height: 1.6; margin-top: 7px; color: #50615e; }
@media(max-width:900px) {
  .controls { grid-template-columns: 1fr 1fr; }
  .lab-metrics { grid-template-columns: 1.25fr 1fr 1.25fr 1fr 1fr; gap: 10px; font-size: 14px; }
  h3 { grid-column: 1 / -1; }
  small { display: inline; margin-left: 6px; }
  .headings { display: none; }
  article:first-of-type { border-top: none; }
}
@media(max-width:600px) {
  .lab { padding-top: 24px; }
  .reading { grid-template-columns: 1fr; gap: 20px; }
  .controls { gap: 12px 8px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .controls label { font-size: 13px; }
  .controls label:first-child { grid-column: 1 / -1; }
  .controls button.primary { grid-column: 1 / -1; min-height: 42px; }
  article { padding: 16px; }
  .lab-metrics { grid-template-columns: repeat(3, 1fr); gap: 10px 6px; }
  .score { grid-column: span 2; }
  .track { max-width: 90%; }
  small { display: block; margin-left: 0; }
}
</style>
