<template>
  <section class="section page"><div class="container"><div class="glass-panel card">
    <span class="eyebrow">ACCOUNT RECOVERY</span><h1>Choose a new password</h1>
    <form v-if="!complete" class="form-stack" @submit.prevent="submit"><div class="field"><label for="password">New password</label><input id="password" v-model="password" type="password" required minlength="12" maxlength="128" autocomplete="new-password" /></div><div class="field"><label for="confirm">Confirm new password</label><input id="confirm" v-model="confirm" type="password" required maxlength="128" autocomplete="new-password" /></div><p v-if="error" class="error">{{ error }}</p><button class="btn btn-primary" :disabled="busy || !token">{{ busy ? "Updating…" : "Update password" }}</button></form>
    <div v-else><p>{{ message }}</p><router-link class="btn btn-primary" to="/login">Continue to sign in</router-link></div>
    <router-link v-if="!complete" class="link" to="/login">Back to sign in</router-link>
  </div></div></section>
</template>
<script setup>
import { computed, ref } from "vue"; import { useRoute } from "vue-router"; import { useAuthStore } from "../store/auth";
const route=useRoute();const auth=useAuthStore();const token=computed(()=>typeof route.query.token==="string"?route.query.token:"");const password=ref("");const confirm=ref("");const busy=ref(false);const complete=ref(false);const error=ref("");const message=ref("");
async function submit(){error.value="";if(!token.value){error.value="The reset link is missing. Request a new one.";return;}if(password.value!==confirm.value){error.value="The passwords do not match.";return;}busy.value=true;try{const r=await auth.resetPassword(token.value,password.value);message.value=r.message;complete.value=true;}catch(e){error.value=e?.response?.data?.detail||"The password could not be updated.";}finally{busy.value=false;}}
</script>
<style scoped>.page{padding-top:90px}.card{max-width:520px;margin:0 auto;padding:34px;display:flex;flex-direction:column;gap:17px}.card h1{font-size:1.8rem}.form-stack,.field{display:flex;flex-direction:column;gap:9px}.field label{font-size:.84rem;color:var(--text-secondary)}.error{color:#fca5a5;font-size:.84rem}.link{color:var(--teal-soft);font-size:.85rem}</style>
