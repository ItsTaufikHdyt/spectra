<template>
  <!-- Nyala/mati dibedakan oleh POSISI kenop (kiri/kanan), tanda centang, dan warna; tepi trek memakai warna teks
       redup (kontras >= 3:1 terhadap kartu di kedua tema), jadi tetap terbaca di atas peta dasar apa pun. -->
  <button
    type="button"
    role="switch"
    :aria-checked="String(nyala)"
    :disabled="disabled"
    class="relative w-10 h-6 shrink-0 rounded-full border-2 motion-safe:transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
    :class="nyala ? 'bg-bontang-accent border-bontang-accent' : 'bg-bontang-ink border-bontang-muted'"
  >
    <span
      class="absolute top-0.5 left-0.5 w-4 h-4 rounded-full grid place-items-center motion-safe:transition-transform"
      :class="nyala ? 'translate-x-4 bg-bontang-accent-ink text-bontang-accent' : 'bg-bontang-muted'"
      aria-hidden="true"
    >
      <svg v-if="nyala" viewBox="0 0 12 12" class="w-2.5 h-2.5"><path d="M2.5 6.2l2.3 2.3 4.7-5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" /></svg>
    </span>
  </button>
</template>

<script setup>
defineProps({ nyala: { type: Boolean, default: false }, disabled: { type: Boolean, default: false } });
</script>
