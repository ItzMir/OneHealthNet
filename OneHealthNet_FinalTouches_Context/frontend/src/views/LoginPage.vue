<template>
  <section class="account-page section"><div class="container account-wrap">
    <div class="account-intro"><span class="eyebrow">WELCOME BACK</span><h1>Your health journey,<br><span class="gradient-text-animated">all in one place.</span></h1><p>Sign in to continue your OneHealthNet experience and access your saved account information.</p></div>
    <form class="glass-panel account-card" @submit.prevent="submit">
      <div><span class="eyebrow">ACCOUNT ACCESS</span><h2>Sign in</h2><p class="muted">Enter the email address and password associated with your account.</p></div>
      <div class="field"><label for="email">Email address</label><input id="email" v-model.trim="form.email" type="email" autocomplete="email" required maxlength="254" /></div>
      <div class="field"><label for="password">Password</label><input id="password" v-model="form.password" type="password" autocomplete="current-password" required maxlength="128" /></div>
      <p v-if="error" class="form-error" role="alert">{{ error }}</p>
      <button class="btn btn-primary submit-btn" type="submit" :disabled="busy">{{ busy ? "Signing in…" : "Sign in to OneHealthNet" }}</button>
      <div class="form-links"><router-link to="/forgot-password">Forgot password?</router-link><router-link to="/register">Create an account</router-link></div>
      <p class="fine-print">OneHealthNet provides screening-oriented information and does not diagnose disease or replace professional medical care.</p>
    </form>
  </div></section>
</template>
<script setup>
import { reactive, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useAuthStore } from "../store/auth";
const auth = useAuthStore(); const router = useRouter(); const route = useRoute();
const form = reactive({ email: "", password: "" }); const busy = ref(false); const error = ref("");
async function submit() {
  busy.value = true; error.value = "";
  try { await auth.login(form); const target = typeof route.query.redirect === "string" ? route.query.redirect : "/profile"; await router.replace(target); }
  catch (err) { error.value = err?.response?.data?.detail || "We could not sign you in. Check your details and try again."; }
  finally { busy.value = false; }
}
</script>
<style scoped>
.account-page{padding-top:70px}.account-wrap{display:grid;grid-template-columns:1fr minmax(320px,480px);align-items:center;gap:64px;max-width:1120px}.account-intro h1{font-size:clamp(2.3rem,5vw,3.8rem);line-height:1.08;margin:16px 0}.account-intro p{max-width:480px;font-size:1rem;line-height:1.7}.account-card{padding:34px;display:flex;flex-direction:column;gap:20px}.account-card h2{font-size:1.6rem;margin:8px 0}.muted{font-size:.86rem}.field{display:flex;flex-direction:column;gap:7px}.field label{font-size:.84rem;color:var(--text-secondary)}.field input{width:100%}.submit-btn{width:100%}.form-links{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;font-size:.83rem}.form-links a{color:var(--teal-soft)}.fine-print{font-size:.72rem;color:var(--text-muted);line-height:1.6}.form-error{color:#fca5a5;font-size:.84rem}@media(max-width:800px){.account-wrap{grid-template-columns:1fr;gap:30px;max-width:560px}.account-intro h1{font-size:2.6rem}.account-card{padding:26px}}
</style>
