<template>
  <header class="nav-wrap" :class="{ scrolled }">
    <div class="nav-brand">
      <router-link to="/" class="brand-link">
        <span class="brand-mark" aria-hidden="true"></span>
        <span class="brand-text">OneHealth<span class="gradient-text">-ML</span></span>
      </router-link>
    </div>

    <nav class="nav-dock glass-panel" aria-label="Primary">
      <div class="indicator" :style="indicatorStyle" aria-hidden="true"></div>
      <router-link
        v-for="(item, i) in items"
        :key="item.to"
        :ref="(el) => setItemRef(el, i)"
        :to="item.to"
        class="nav-item"
        :class="{ active: isActive(item.to) }"
      >
        <component :is="item.icon" class="nav-icon" :size="16" :stroke-width="2.1" />
        <span>{{ item.label }}</span>
      </router-link>
    </nav>

    <router-link to="/assessment" class="btn btn-primary nav-cta">Start Assessment</router-link>

    <button class="nav-menu-btn" @click="menuOpen = !menuOpen" :aria-expanded="menuOpen" aria-label="Toggle menu">
      <span></span><span></span><span></span>
    </button>

    <transition name="page-fade">
      <div v-if="menuOpen" class="mobile-menu glass-panel">
        <router-link v-for="item in items" :key="item.to" :to="item.to" class="mobile-item" @click="menuOpen = false">
          <component :is="item.icon" :size="17" :stroke-width="2" />
          {{ item.label }}
        </router-link>
        <router-link to="/assessment" class="btn btn-primary" @click="menuOpen = false">Start Assessment</router-link>
      </div>
    </transition>
  </header>
</template>

<script setup>
import {
  Compass,
  FileText,
  FlaskConical,
  House,
  Lightbulb,
  Sparkles,
  Stethoscope,
  TrendingUp,
} from "lucide-vue-next";
import { nextTick, onMounted, onUnmounted, reactive, ref, watch } from "vue";
import { useRoute } from "vue-router";

const route = useRoute();
const menuOpen = ref(false);
const scrolled = ref(false);

const items = [
  { to: "/", label: "Home", icon: House },
  { to: "/assessment", label: "Assessment", icon: Stethoscope },
  { to: "/progress", label: "Progress", icon: TrendingUp },
  { to: "/recommendations", label: "Recommendations", icon: Lightbulb },
  { to: "/research", label: "Research", icon: FlaskConical },
  { to: "/docs", label: "Docs", icon: FileText },
  { to: "/assistant", label: "Assistant", icon: Sparkles },
  { to: "/vision", label: "Vision", icon: Compass },
];

const itemRefs = ref([]);
function setItemRef(el, i) {
  if (el) itemRefs.value[i] = el.$el || el;
}

function isActive(to) {
  return to === "/" ? route.path === "/" : route.path.startsWith(to);
}

const indicatorStyle = reactive({ transform: "translateX(0)", width: "0px", opacity: 0 });

async function updateIndicator() {
  await nextTick();
  const idx = items.findIndex((it) => isActive(it.to));
  const el = itemRefs.value[idx];
  if (!el) {
    indicatorStyle.opacity = 0;
    return;
  }
  indicatorStyle.transform = `translateX(${el.offsetLeft}px)`;
  indicatorStyle.width = `${el.offsetWidth}px`;
  indicatorStyle.opacity = 1;
}

function onScroll() {
  scrolled.value = window.scrollY > 24;
}

onMounted(() => {
  updateIndicator();
  window.addEventListener("resize", updateIndicator);
  window.addEventListener("scroll", onScroll, { passive: true });
});
onUnmounted(() => {
  window.removeEventListener("resize", updateIndicator);
  window.removeEventListener("scroll", onScroll);
});
watch(() => route.path, updateIndicator);
</script>

<style scoped>
.nav-wrap {
  position: fixed;
  top: 18px;
  left: 0;
  right: 0;
  z-index: 50;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 28px;
  gap: 16px;
  transition: top 0.3s ease;
}

.nav-wrap.scrolled {
  top: 10px;
}

.brand-link {
  display: flex;
  align-items: center;
  gap: 10px;
}

.brand-mark {
  width: 28px;
  height: 28px;
  border-radius: 9px;
  background: conic-gradient(from 140deg, var(--teal), var(--blue), var(--violet), var(--teal));
  box-shadow: 0 0 18px rgba(45, 212, 191, 0.35);
  animation: hue-drift 8s linear infinite;
}

@keyframes hue-drift {
  to {
    filter: hue-rotate(360deg);
  }
}

.brand-text {
  font-family: var(--font-display);
  font-weight: 700;
  font-size: 1.05rem;
  color: var(--text-primary);
}

.nav-dock {
  position: relative;
  display: flex;
  align-items: center;
  gap: 2px;
  padding: 7px;
  border-radius: 999px;
  margin: 0 auto;
  transition: box-shadow 0.3s ease;
}

.nav-wrap.scrolled .nav-dock {
  box-shadow: 0 12px 40px -18px rgba(45, 212, 191, 0.25);
}

.nav-item {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 9px 14px;
  border-radius: 999px;
  font-size: 0.84rem;
  font-weight: 500;
  color: var(--text-secondary);
  transition: color 0.25s ease, background 0.25s ease;
  white-space: nowrap;
}

.nav-item:hover:not(.active) {
  color: var(--text-primary);
  background: rgba(255, 255, 255, 0.04);
}

.nav-icon {
  flex-shrink: 0;
}

.nav-item.active {
  color: #04141a;
}

.indicator {
  position: absolute;
  top: 6px;
  left: 0;
  height: calc(100% - 12px);
  border-radius: 999px;
  background: linear-gradient(120deg, var(--teal) 0%, var(--blue) 60%, var(--violet) 120%);
  transition: transform 0.5s cubic-bezier(0.65, 0, 0.35, 1), width 0.5s cubic-bezier(0.65, 0, 0.35, 1);
  z-index: 1;
  box-shadow: 0 0 20px rgba(45, 212, 191, 0.35);
}

.nav-cta {
  padding: 10px 22px;
  font-size: 0.88rem;
}

.nav-menu-btn {
  display: none;
  flex-direction: column;
  gap: 4px;
  background: none;
  border: none;
  padding: 8px;
}

.nav-menu-btn span {
  width: 20px;
  height: 2px;
  background: var(--text-primary);
  border-radius: 2px;
}

.mobile-menu {
  position: absolute;
  top: 62px;
  right: 20px;
  left: 20px;
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.mobile-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 6px;
  color: var(--text-secondary);
  font-weight: 500;
}

@media (max-width: 980px) {
  .nav-dock,
  .nav-cta {
    display: none;
  }
  .nav-menu-btn {
    display: flex;
  }
}
</style>
