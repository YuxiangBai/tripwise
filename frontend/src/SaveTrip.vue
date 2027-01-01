<script setup>
import { nextTick, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Bookmark, Check, Copy, LoaderCircle, X } from 'lucide-vue-next'
import { useTrip, money } from './trip'

const trip = useTrip()
const router = useRouter()
const dialog = ref()
const nameField = ref()
const name = ref('')
const saving = ref(false)
const error = ref('')

async function show() {
  name.value = trip.active.saved?.name || ''
  error.value = ''
  dialog.value.showModal()
  await nextTick()
  nameField.value.select()
}

async function save(copy) {
  if (saving.value) return
  if (!name.value.trim()) {
    error.value = 'Enter a name for this trip before saving.'
    nameField.value.focus()
    return
  }
  saving.value = true
  error.value = ''
  try {
    await trip.save(name.value, copy)
    dialog.value.close()
    await router.replace(trip.itineraryPath)
  } catch (e) { error.value = e.message }
  finally { saving.value = false }
}
</script>

<template>
  <button class="secondary save-trip" :disabled="trip.draftChanged" @click="show">
    <Bookmark v-if="trip.unsaved"/><Check v-else/>
    {{ trip.active.saved ? 'Save changes' : 'Save trip' }}
  </button>
  <dialog ref="dialog" class="save-dialog" aria-labelledby="save-title" @cancel="saving && $event.preventDefault()">
    <button type="button" class="icon close" aria-label="Close" :disabled="saving" @click="dialog.close()"><X/></button>
    <h2 id="save-title">{{ trip.active.saved ? 'Update trip' : 'Save trip' }}</h2>
    <p class="sub">{{ trip.active.plan.days.length }} {{ trip.active.plan.days.length === 1 ? 'day' : 'days' }} in NYC · {{ money(trip.active.plan.total_cents) }} estimated</p>
    <form @submit.prevent="save(false)">
      <label>Trip name
        <div class="field"><input ref="nameField" v-model="name" required maxlength="80" placeholder="Midtown weekend" :disabled="saving"></div>
      </label>
      <p class="note" v-if="trip.active.saved">Update “{{ trip.active.saved.name }}” with this schedule and progress, or save a separate copy.</p>
      <p class="note" v-else>Find your itinerary and progress in My trips on this computer.</p>
      <p role="alert" v-if="error">{{ error }}</p>
      <div class="flex gap-3 mt-6">
        <button v-if="trip.active.saved" type="button" class="secondary grow" @click="save(true)" :disabled="saving"><Copy/>Save a copy</button>
        <button class="primary grow" :disabled="saving">
          <LoaderCircle v-if="saving" class="animate-spin"/>{{ trip.active.saved ? 'Save changes' : 'Save trip' }}
        </button>
      </div>
    </form>
  </dialog>
</template>
