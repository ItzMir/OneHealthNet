<template>
  <section class="section settings-page"><div class="container settings-wrap">
    <header class="page-head"><span class="eyebrow">ACCOUNT PREFERENCES</span><h1>Settings</h1><p>Manage how you use OneHealthNet and protect access to your account.</p></header>
    <div class="settings-grid">
      <section class="glass-panel settings-card">
        <div class="card-head"><h2>Preferences</h2><p>These preferences apply to your OneHealthNet account.</p></div>
        <form class="settings-form" @submit.prevent="saveSettings">
          <div class="field-row"><div><label for="language">Preferred language</label><small>Used for patient-facing content as multilingual interface support is added.</small></div><select id="language" v-model="prefs.language"><option value="en">English</option><option value="bn">বাংলা</option></select></div>
          <div class="field-row"><div><label for="timezone">Time zone</label><small>Used for dates and reminders.</small></div><input id="timezone" v-model.trim="prefs.timezone" maxlength="64" /></div>
          <div class="toggle-row"><div><strong>Email notifications</strong><small>Account and important service messages.</small></div><input v-model="prefs.email_notifications" type="checkbox" /></div>
          <div class="toggle-row"><div><strong>SMS notifications</strong><small>Optional messages to a verified mobile number. SMS delivery is not enabled yet.</small></div><input v-model="prefs.sms_notifications" type="checkbox" disabled /></div>
          <div class="toggle-row"><div><strong>Appointment reminders</strong><small>Reminders for planned follow-up.</small></div><input v-model="prefs.appointment_reminders" type="checkbox" /></div>
          <div class="toggle-row"><div><strong>Product updates</strong><small>Occasional updates about OneHealthNet features.</small></div><input v-model="prefs.product_updates" type="checkbox" /></div>
          <p v-if="settingsError" class="error">{{ settingsError }}</p>
          <div class="actions"><button class="btn btn-primary" :disabled="saving">{{ saving ? "Saving…" : "Save preferences" }}</button><span v-if="settingsSaved" class="saved">Saved</span></div>
        </form>
      </section>

      <section class="glass-panel settings-card security-card">
        <div class="card-head"><h2>Security</h2><p>Change your account password.</p></div>
        <form class="settings-form" @submit.prevent="savePassword">
          <div class="field"><label for="current">Current password</label><input id="current" v-model="password.current_password" type="password" autocomplete="current-password" required maxlength="128" /></div>
          <div class="field"><label for="new">New password</label><input id="new" v-model="password.new_password" type="password" autocomplete="new-password" required minlength="12" maxlength="128" /><small>Use at least 12 characters.</small></div>
          <div class="field"><label for="confirm">Confirm new password</label><input id="confirm" v-model="confirmPassword" type="password" autocomplete="new-password" required maxlength="128" /></div>
          <p v-if="passwordError" class="error">{{ passwordError }}</p>
          <button class="btn btn-ghost" :disabled="changingPassword">{{ changingPassword ? "Updating…" : "Change password" }}</button>
          <p v-if="passwordMessage" class="success">{{ passwordMessage }}</p>
        </form>
      </section>
    </div>
    <p class="privacy-note">Health information is sensitive. Do not use a shared device without signing out. Additional patient-data privacy, consent and account-management controls will be enabled as the patient-record features are implemented.</p>
  </div></section>
</template>
<script setup>
import { onMounted, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { useAuthStore } from "../store/auth";
const auth=useAuthStore();const router=useRouter();
const prefs=reactive({language:"en",timezone:"Asia/Dhaka",theme:"system",email_notifications:true,sms_notifications:false,appointment_reminders:true,product_updates:false});
const password=reactive({current_password:"",new_password:""});const confirmPassword=ref("");
const saving=ref(false);const settingsError=ref("");const settingsSaved=ref(false);const changingPassword=ref(false);const passwordError=ref("");const passwordMessage=ref("");
onMounted(async()=>{try{Object.assign(prefs,await auth.getSettings());}catch(e){settingsError.value=e?.response?.data?.detail||"Could not load settings.";}});
async function saveSettings(){saving.value=true;settingsError.value="";settingsSaved.value=false;try{Object.assign(prefs,await auth.saveSettings(prefs));settingsSaved.value=true;}catch(e){settingsError.value=e?.response?.data?.detail||"Could not save settings.";}finally{saving.value=false;}}
async function savePassword(){passwordError.value="";passwordMessage.value="";if(password.new_password!==confirmPassword.value){passwordError.value="The new passwords do not match.";return;}if(password.new_password===password.current_password){passwordError.value="Choose a password different from your current password.";return;}changingPassword.value=true;try{const r=await auth.changePassword(password);passwordMessage.value=r.message;password.current_password="";password.new_password="";confirmPassword.value="";await auth.logout();await router.replace("/login");}catch(e){passwordError.value=e?.response?.data?.detail||"Could not change password.";}finally{changingPassword.value=false;}}
</script>
<style scoped>
.settings-wrap{max-width:1120px}.page-head{max-width:650px;margin-bottom:32px}.page-head h1{font-size:2.2rem;margin:10px 0}.page-head p{line-height:1.7}.settings-grid{display:grid;grid-template-columns:1.2fr .8fr;gap:20px}.settings-card{padding:28px}.card-head{margin-bottom:22px}.card-head h2{font-size:1.15rem}.card-head p{font-size:.81rem;margin-top:6px}.settings-form{display:flex;flex-direction:column;gap:16px}.field-row,.toggle-row{display:grid;grid-template-columns:1fr minmax(180px,240px);align-items:center;gap:16px;padding:12px 0;border-bottom:1px solid var(--border-glass)}.field-row label,.toggle-row strong{font-size:.85rem;color:var(--text-primary)}.field-row small,.toggle-row small{display:block;font-size:.73rem;color:var(--text-muted);margin-top:4px}.field-row input,.field-row select{width:100%}.toggle-row{grid-template-columns:1fr auto}.toggle-row input{width:18px;height:18px;accent-color:var(--teal)}.toggle-row input:disabled{opacity:.45}.field{display:flex;flex-direction:column;gap:7px}.field label{font-size:.82rem;color:var(--text-secondary)}.field small{font-size:.73rem;color:var(--text-muted)}.actions{display:flex;align-items:center;gap:14px}.saved,.success{color:#6ee7b7;font-size:.8rem}.error{color:#fca5a5;font-size:.82rem}.privacy-note{font-size:.78rem;color:var(--text-muted);line-height:1.6;margin-top:22px;max-width:900px}@media(max-width:850px){.settings-grid{grid-template-columns:1fr}.settings-card{padding:22px}}@media(max-width:560px){.field-row{grid-template-columns:1fr}.field-row select,.field-row input{max-width:none}}
</style>
