<template>
  <section class="account-page section"><div class="container account-wrap">
    <div class="account-intro"><span class="eyebrow">CREATE YOUR ACCOUNT</span><h1>Make space for<br><span class="gradient-text-animated">better health conversations.</span></h1><p>Create a secure account to start organising your health information and preparing for clinician conversations.</p></div>
    <div class="glass-panel account-card">
      <template v-if="!submitted">
        <div><span class="eyebrow">ONEHEALTHNET ACCOUNT</span><h2>Create account</h2><p class="muted">Use an email address you can access. We will send you a verification link.</p></div>
        <form class="form-stack" @submit.prevent="submit">
          <div class="field"><label for="fullName">Full name</label><input id="fullName" v-model.trim="form.full_name" autocomplete="name" required minlength="2" maxlength="160" /></div>
          <div class="field"><label for="email">Email address</label><input id="email" v-model.trim="form.email" type="email" autocomplete="email" required maxlength="254" /></div>
          <div class="field"><label for="language">Preferred language</label><select id="language" v-model="form.preferred_language"><option value="en">English</option><option value="bn">বাংলা</option></select></div>
          <div class="field"><label for="password">Create password</label><input id="password" v-model="form.password" type="password" autocomplete="new-password" required minlength="12" maxlength="128" /><small>Use at least 12 characters. Avoid reusing a password from another account.</small></div>
          <div class="field"><label for="confirm">Confirm password</label><input id="confirm" v-model="confirmPassword" type="password" autocomplete="new-password" required maxlength="128" /></div>
          <label class="acknowledge"><input type="checkbox" v-model="understood" required /><span>I understand OneHealthNet provides screening support, not a diagnosis or medical treatment.</span></label>
          <p v-if="error" class="form-error" role="alert">{{ error }}</p>
          <button class="btn btn-primary submit-btn" type="submit" :disabled="busy">{{ busy ? "Creating account…" : "Create account" }}</button>
        </form>
      </template>
      <div v-else class="success-state">
        <span class="success-icon">✓</span><h2>Check your email</h2><p>{{ message }}</p>
        <a v-if="developmentLink" class="dev-link" :href="developmentLink">Open development verification link</a>
        <div class="field resend"><label for="resendEmail">Didn't receive the email?</label><input id="resendEmail" v-model.trim="resendEmail" type="email" placeholder="Your account email" /></div>
        <button class="btn btn-ghost submit-btn" :disabled="resending || !resendEmail" @click="resend">{{ resending ? "Sending…" : "Resend verification email" }}</button>
        <router-link to="/login" class="text-link">Back to sign in</router-link>
        <p v-if="resendMessage" class="muted">{{ resendMessage }}</p>
      </div>
    </div>
  </div></section>
</template>
<script setup>
import { reactive, ref } from "vue";
import { useAuthStore } from "../store/auth";
const auth = useAuthStore();
const form = reactive({ full_name: "", email: "", password: "", preferred_language: "en" });
const confirmPassword = ref(""); const understood = ref(false); const busy = ref(false); const error = ref("");
const submitted = ref(false); const message = ref(""); const developmentLink = ref("");
const resendEmail = ref(""); const resending = ref(false); const resendMessage = ref("");
async function submit() {
  error.value = "";
  if (form.password !== confirmPassword.value) { error.value = "The passwords do not match."; return; }
  if (!understood.value) { error.value = "Please acknowledge the screening limitation."; return; }
  busy.value = true;
  try {
    const result = await auth.register(form);
    message.value = result.message; developmentLink.value = result.development_link || "";
    resendEmail.value = form.email; submitted.value = true;
  } catch (err) {
    const detail = err?.response?.data?.detail;
    if (err?.response?.status === 503 && String(detail || "").toLowerCase().includes("account was created")) {
      message.value = detail;
      resendEmail.value = form.email; submitted.value = true;
    } else { error.value = detail || "We could not create your account. Please review the information and try again."; }
  }
  finally { busy.value = false; }
}
async function resend() {
  resending.value = true; resendMessage.value = "";
  try { const result = await auth.resendVerification(resendEmail.value); if (result.development_link) developmentLink.value = result.development_link; resendMessage.value = result.message; }
  catch (err) { resendMessage.value = err?.response?.data?.detail || "Email delivery is temporarily unavailable."; }
  finally { resending.value = false; }
}
</script>
<style scoped>
.account-page{padding-top:60px}.account-wrap{display:grid;grid-template-columns:1fr minmax(340px,500px);align-items:start;gap:56px;max-width:1160px}.account-intro{padding-top:30px}.account-intro h1{font-size:clamp(2.2rem,4.8vw,3.6rem);line-height:1.1;margin:16px 0}.account-intro p{max-width:480px;font-size:1rem;line-height:1.7}.account-card{padding:30px;display:flex;flex-direction:column;gap:18px}.account-card h2{font-size:1.6rem;margin:8px 0}.muted{font-size:.85rem;line-height:1.6}.form-stack{display:flex;flex-direction:column;gap:15px}.field{display:flex;flex-direction:column;gap:6px}.field label{font-size:.82rem;color:var(--text-secondary)}.field small{font-size:.72rem;color:var(--text-muted)}.field input,.field select{width:100%}.acknowledge{display:flex;align-items:flex-start;gap:9px;font-size:.78rem;color:var(--text-secondary)}.acknowledge input{width:auto;margin-top:3px}.submit-btn{width:100%}.form-error{font-size:.82rem;color:#fca5a5}.success-state{display:flex;flex-direction:column;align-items:flex-start;gap:14px}.success-icon{display:grid;place-items:center;width:42px;height:42px;border-radius:50%;background:rgba(52,211,153,.14);color:#6ee7b7;font-size:1.2rem}.success-state h2{font-size:1.5rem}.dev-link,.text-link{color:var(--teal-soft);font-size:.85rem}.resend{width:100%;margin-top:12px}@media(max-width:840px){.account-wrap{grid-template-columns:1fr;gap:25px;max-width:560px}.account-intro{padding-top:0}.account-intro h1{font-size:2.5rem}}
</style>
