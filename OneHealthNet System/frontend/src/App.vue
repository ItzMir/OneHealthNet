<template>
  <div class="app-shell">
    <transition name="page-fade">
      <div v-if="apiStatus.checked && apiStatus.usingMock" class="demo-banner" role="status">
        The API is unavailable. Public condition descriptions may use sample fallback content; predictions and document extraction are not simulated.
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
import { watch } from "vue";
import { apiStatus } from "./api/client";
import NavBar from "./components/NavBar.vue";
import SiteFooter from "./components/SiteFooter.vue";
import { useAuthStore } from "./store/auth";
import { useAssessmentStore } from "./store/assessment";
import { useProgressStore } from "./store/progress";

const auth = useAuthStore();
const assessment = useAssessmentStore();
const progress = useProgressStore();

// Never leave one account's in-memory assessment visible after logout/account switch.
watch(() => auth.user?.id || null, (newId, oldId) => {
  if (oldId && newId !== oldId) {
    assessment.reset();
    progress.clearInMemory();
  }
});
</script>

<style scoped>
.app-shell{min-height:100vh;display:flex;flex-direction:column}main{flex:1;padding-top:88px}.demo-banner{position:fixed;top:0;left:0;right:0;z-index:60;text-align:center;font-size:.78rem;padding:8px 16px;background:rgba(251,191,36,.14);border-bottom:1px solid rgba(251,191,36,.3);color:#fde68a}
</style>
