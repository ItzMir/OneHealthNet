<template>
  <section class="section page"><div class="container"><div class="glass-panel card">
    <span class="eyebrow">ACCOUNT RECOVERY</span><h1>Reset your password</h1>
    <p>Enter the email address associated with your account. If an account exists, we will send a password reset link.</p>
    <form v-if="!sent" class="form-stack" @submit.prevent="submit"><div class="field"><label for="email">Email address</label><input id="email" v-model.trim="email" type="email" required autocomplete="email" /></div><p v-if="error" class="error">{{ error }}</p><button class="btn btn-primary" :disabled="busy">{{ busy ? "Sending…" : "Send reset link" }}</button></form>
    <div v-else class="success"><p>{{ message }}</p><a v-if="developmentLink" :href="developmentLink">Open development reset link</a></div>
    <router-link to="/login" class="link">Back to sign in</router-link>
  </div></div></section>
</template>
<script setup>
import { ref } from "vue"; import { useAuthStore } from "../store/auth";
const auth=useAuthStore(); const email=ref(""); const busy=ref(false); const sent=ref(false); const error=ref(""); const message=ref(""); const developmentLink=ref("");
async function submit(){busy.value=true;error.value="";try{const r=await auth.requestPasswordReset(email.value);message.value=r.message;developmentLink.value=r.development_link||"";sent.value=true;}catch(e){error.value=e?.response?.data?.detail||"Could not request a reset link.";}finally{busy.value=false;}}
</script>
<style scoped>.page{padding-top:90px}.card{max-width:520px;margin:0 auto;padding:34px;display:flex;flex-direction:column;gap:17px}.card h1{font-size:1.8rem}.card p{font-size:.9rem}.form-stack,.field{display:flex;flex-direction:column;gap:9px}.field label{font-size:.84rem;color:var(--text-secondary)}.error{color:#fca5a5}.success{display:flex;flex-direction:column;gap:10px}.success a,.link{color:var(--teal-soft);font-size:.85rem}.link{margin-top:4px}</style>
