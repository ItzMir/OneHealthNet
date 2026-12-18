<template>
  <header class="nav-wrap" :class="{ scrolled }">
    <router-link to="/" class="brand-link" aria-label="OneHealthNet home">
      <span class="brand-mark" aria-hidden="true"></span>
      <span class="brand-text">OneHealth<span class="gradient-text">Net</span></span>
    </router-link>

    <nav class="nav-dock glass-panel" aria-label="Primary navigation">
      <router-link v-for="item in navItems" :key="item.to" :to="item.to" class="nav-item" :class="{ active: isActive(item.to) }">
        {{ item.label }}
      </router-link>
    </nav>

    <div class="nav-actions">
      <template v-if="auth.isAuthenticated">
        <router-link to="/profile" class="account-link">{{ auth.user?.full_name?.split(" ")[0] || "My account" }}</router-link>
        <button class="btn btn-ghost nav-cta" :disabled="loggingOut" @click="signOut">{{ loggingOut ? "Signing out…" : "Sign out" }}</button>
      </template>
      <template v-else>
        <router-link to="/login" class="account-link">Sign in</router-link>
        <router-link to="/register" class="btn btn-primary nav-cta">Create account</router-link>
      </template>
    </div>

    <button class="nav-menu-btn" :aria-expanded="menuOpen" aria-label="Toggle navigation" @click="menuOpen = !menuOpen"><span></span><span></span><span></span></button>
    <transition name="page-fade">
      <div v-if="menuOpen" class="mobile-menu glass-panel">
        <router-link v-for="item in navItems" :key="item.to" :to="item.to" class="mobile-item" @click="menuOpen = false">{{ item.label }}</router-link>
        <router-link v-if="auth.isAuthenticated" to="/profile" class="mobile-item" @click="menuOpen = false">My profile</router-link>
        <router-link v-if="auth.isAuthenticated" to="/settings" class="mobile-item" @click="menuOpen = false">Settings</router-link>
        <router-link v-if="!auth.isAuthenticated" to="/login" class="btn btn-ghost" @click="menuOpen = false">Sign in</router-link>
        <router-link v-if="!auth.isAuthenticated" to="/register" class="btn btn-primary" @click="menuOpen = false">Create account</router-link>
        <button v-if="auth.isAuthenticated" class="btn btn-ghost" :disabled="loggingOut" @click="signOut">Sign out</button>
      </div>
    </transition>
  </header>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useAuthStore } from "../store/auth";

const route = useRoute();
const router = useRouter();
const auth = useAuthStore();
const menuOpen = ref(false);
const scrolled = ref(false);
const loggingOut = ref(false);
const navItems = computed(() => auth.isAuthenticated
  ? [
      { to: "/", label: "Home" },
      { to: "/assessment", label: "Assessment" },
      { to: "/progress", label: "Progress" },
      { to: "/recommendations", label: "Appointment prep" },
      { to: "/how-it-works", label: "How it works" },
    ]
  : [{ to: "/", label: "Home" }, { to: "/how-it-works", label: "How it works" }]
);
function isActive(path) { return path === "/" ? route.path === "/" : route.path.startsWith(path); }
function onScroll() { scrolled.value = window.scrollY > 24; }
async function signOut() {
  loggingOut.value = true;
  try { await auth.logout(); } catch { auth.clearSession(); }
  finally { loggingOut.value = false; menuOpen.value = false; await router.push("/"); }
}
onMounted(() => window.addEventListener("scroll", onScroll, { passive: true }));
onUnmounted(() => window.removeEventListener("scroll", onScroll));
watch(() => route.path, () => { menuOpen.value = false; });
</script>

<style scoped>
.nav-wrap{position:fixed;top:16px;left:0;right:0;z-index:50;display:flex;align-items:center;justify-content:space-between;padding:0 28px;gap:16px;transition:top .25s ease}.nav-wrap.scrolled{top:8px}.brand-link{display:flex;align-items:center;gap:10px;min-width:max-content}.brand-mark{width:30px;height:30px;border-radius:10px;background:linear-gradient(140deg,var(--teal),var(--blue),var(--violet));box-shadow:0 0 18px rgba(45,212,191,.28)}.brand-text{font-family:var(--font-display);font-weight:800;font-size:1.05rem;color:var(--text-primary)}.nav-dock{display:flex;align-items:center;gap:2px;padding:6px;border-radius:999px;margin:0 auto}.nav-item{padding:9px 12px;border-radius:999px;font-size:.81rem;color:var(--text-secondary);white-space:nowrap}.nav-item:hover,.nav-item.active{color:var(--text-primary);background:rgba(45,212,191,.1)}.nav-actions{display:flex;align-items:center;gap:14px;min-width:max-content}.account-link{font-size:.88rem;color:var(--text-secondary)}.account-link:hover{color:var(--teal-soft)}.nav-cta{padding:9px 17px;font-size:.84rem}.nav-menu-btn{display:none;flex-direction:column;gap:4px;background:none;border:0;padding:8px}.nav-menu-btn span{width:21px;height:2px;background:var(--text-primary);border-radius:3px}.mobile-menu{position:absolute;top:58px;right:16px;left:16px;padding:18px;display:flex;flex-direction:column;gap:9px}.mobile-item{padding:10px 6px;color:var(--text-secondary)}@media(max-width:1120px){.nav-dock,.nav-actions{display:none}.nav-menu-btn{display:flex}}@media(max-width:720px){.nav-wrap{padding:0 18px}}
</style>
