<template>
  <div class="min-h-screen bg-bontang-ink text-bontang-text">
    <HomeHeader />
    <main id="konten">
      <HeroSection />
      <KondisiTerkini />
      <ModulSection />
      <CeritaSection />
      <PipelineSection />
      <KelurahanSection />
      <SumberSection />
    </main>
    <SiteFooter />
  </div>
</template>

<script setup>
import HomeHeader from '@/components/home/HomeHeader.vue';
import HeroSection from '@/components/home/HeroSection.vue';
import KondisiTerkini from '@/components/home/KondisiTerkini.vue';
import ModulSection from '@/components/home/ModulSection.vue';
import CeritaSection from '@/components/home/CeritaSection.vue';
import PipelineSection from '@/components/home/PipelineSection.vue';
import KelurahanSection from '@/components/home/KelurahanSection.vue';
import SumberSection from '@/components/home/SumberSection.vue';
import SiteFooter from '@/components/home/SiteFooter.vue';
</script>
