<template>
  <dl class="space-y-1 text-small">
    <div v-for="[label, nilai] in baris" :key="label">
      <dt class="font-semibold text-bontang-muted">{{ label }}</dt>
      <dd class="break-words">{{ nilai }}</dd>
    </div>
  </dl>
</template>

<script setup>
import { computed } from 'vue';
import { keterangan } from '@/utils/analisis';

const props = defineProps({ sumber: { type: Object, required: true } });
const baris = computed(() => keterangan(props.sumber));
</script>
