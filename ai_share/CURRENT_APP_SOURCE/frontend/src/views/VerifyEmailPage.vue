<template>
  <section class="section page"><div class="container"><div class="glass-panel card">
    <span class="eyebrow">EMAIL VERIFICATION</span>
    <div v-if="loading"><h1>Verifying your email…</h1><p>Please keep this page open.</p></div>
    <div v-else><h1>{{ success ? "Your email is verified" : "We couldn't verify this link" }}</h1><p>{{ message }}</p><router-link class="btn btn-primary" :to="success ? '/login' : '/register'">{{ success ? "Continue to sign in" : "Return to registration" }}</router-link></div>
  </div></div></section>
</template>
<script setup>
import { onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import { useAuthStore } from "../store/auth";
const route = useRoute(); const auth = useAuthStore();
const loading = ref(true); const success = ref(false); const message = ref("The verification link may have expired or already been used.");
onMounted(async () => {
  const token = typeof route.query.token === "string" ? route.query.token : "";
  if (!token) { loading.value = false; return; }
  try { const result = await auth.verifyEmail(token); success.value = true; message.value = result.message; }
  catch (err) { message.value = err?.response?.data?.detail || message.value; }
  finally { loading.value = false; }
});
</script>
<style scoped>.page{padding-top:90px}.card{max-width:560px;margin:0 auto;padding:36px;display:flex;flex-direction:column;gap:18px}.card h1{font-size:1.8rem;margin:10px 0}.card p{margin-bottom:10px}</style>
