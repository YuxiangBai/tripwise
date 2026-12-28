<script setup>
defineProps({ dates: Array, selected: Number })
defineEmits(['select'])
const shortDate = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric' })
</script>

<template>
  <div v-if="dates.length > 1" class="day-tabs" role="group" aria-label="Trip days">
    <button v-for="(date, i) in dates" :key="date" type="button"
            :aria-pressed="selected === i" @click="$emit('select', i)">
      Day {{ i + 1 }}
      <small>{{ shortDate.format(new Date(date + 'T12:00:00')) }}</small>
    </button>
  </div>
</template>
