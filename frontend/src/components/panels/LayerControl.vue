<template>
  <div class="space-y-3 text-body">
    <!-- Bangunan 3D dimuat per kelurahan (lazy), dinyalakan pengguna -->
    <UiCard id="kartu-aset3d" title="Aset 3D" collapsible><Aset3dPanel /></UiCard>

    <!-- Bangunan/Jalan (tampil/sembunyi yang sudah dimuat) dan Terrain DTM -->
    <UiCard id="kartu-layer-peta" title="Layer peta" collapsible><LayerPetaPanel /></UiCard>

    <!-- Peta dasar bergambar + Overlay Bontang (ortho, kontur, tint) -->
    <UiCard id="kartu-lapisan-dasar" title="Peta dasar" collapsible><LapisanDasarPanel /></UiCard>

    <!-- Mode tampilan: Hemat / Seimbang / Kualitas -->
    <UiCard title="Mode tampilan" collapsible><DisplaySettings /></UiCard>

    <!-- Layer dari geoportal (WFS/CSW lewat backend) -->
    <UiCard id="kartu-geoportal" title="Data geoportal" collapsible><GeoportalPanel /></UiCard>

    <!-- Simulasi: daftar dari registry src/simulations/ -->
    <UiCard title="Simulasi" collapsible><SimulationPanel /></UiCard>
  </div>
</template>

<script setup>
import SimulationPanel from '@/components/simulation/SimulationPanel.vue';
import GeoportalPanel from '@/components/panels/GeoportalPanel.vue';
import Aset3dPanel from '@/components/panels/Aset3dPanel.vue';
import LayerPetaPanel from '@/components/panels/LayerPetaPanel.vue';
import LapisanDasarPanel from '@/components/panels/LapisanDasarPanel.vue';
import UiCard from '@/components/ui/UiCard.vue';
import DisplaySettings from '@/components/panels/DisplaySettings.vue';



</script>
