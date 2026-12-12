<template>
  <div class="app-shell">
    <transition name="page-fade">
      <div v-if="apiStatus.checked && apiStatus.usingMock" class="demo-banner">
        Backend unreachable — showing sample data so the interface stays browsable.
        Start the FastAPI server for real predictions.
      </div>
    </transition>
    <NavBar />
    <main>
      <router-view v-slot="{ Component, route }">
        <transition name="page-fade" mode="out-in">
          <component :is="Component" :key="route.path" />
        </transition>
      </router-view>
    </main>
    <SiteFooter />
  </div>
</template>

<script setup>
import { apiStatus } from "./api/client";
import NavBar from "./components/NavBar.vue";
import SiteFooter from "./components/SiteFooter.vue";
</script>

<style scoped>
.app-shell {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

main {
  flex: 1;
  padding-top: 88px;
}

.demo-banner {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  z-index: 60;
  text-align: center;
  font-size: 0.8rem;
  padding: 8px 16px;
  background: rgba(251, 191, 36, 0.14);
  border-bottom: 1px solid rgba(251, 191, 36, 0.3);
  color: #fde68a;
}
</style>
