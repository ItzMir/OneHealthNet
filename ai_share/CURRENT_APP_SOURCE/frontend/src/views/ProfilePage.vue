<template>
  <section class="section profile-page"><div class="container profile-wrap">
    <header class="page-head"><span class="eyebrow">YOUR ACCOUNT</span><h1>Personal profile</h1><p>Keep your account and basic contact information up to date. Your health records will be managed separately with explicit consent.</p></header>
    <div class="profile-grid">
      <aside class="glass-panel account-side"><div class="avatar">{{ initials }}</div><h2>{{ form.full_name || auth.user?.full_name }}</h2><p>{{ form.email }}</p><span class="account-status">{{ auth.user?.is_email_verified ? "Verified email" : "Email not verified" }}</span><router-link to="/settings" class="side-link">Account settings →</router-link></aside>
      <form class="glass-panel profile-form" @submit.prevent="save">
        <div class="form-head"><div><h2>Profile information</h2><p>Fields marked optional can be left blank.</p></div><span v-if="saved" class="saved">Saved</span></div>
        <div class="form-grid">
          <div class="field"><label for="name">Full name</label><input id="name" v-model.trim="form.full_name" required minlength="2" maxlength="160" /></div>
          <div class="field"><label for="email">Email</label><input id="email" :value="form.email" disabled /></div>
          <div class="field"><label for="phone">Phone number</label><input id="phone" v-model.trim="form.phone_number" type="tel" maxlength="30" placeholder="Optional" /></div>
          <div class="field"><label for="preferred">Preferred name</label><input id="preferred" v-model.trim="form.preferred_name" maxlength="100" /></div>
          <div class="field"><label for="dob">Date of birth</label><input id="dob" v-model="form.date_of_birth" type="date" /></div>
          <div class="field"><label for="sex">Sex at birth (optional)</label><select id="sex" v-model="form.sex_at_birth"><option value="">Prefer not to say</option><option value="female">Female</option><option value="male">Male</option><option value="intersex">Intersex</option><option value="unknown">Unknown</option></select></div>
          <div class="field"><label for="language">Preferred language</label><select id="language" v-model="form.preferred_language"><option value="en">English</option><option value="bn">বাংলা</option></select></div>
          <div class="field"><label for="district">District</label><input id="district" v-model.trim="form.district" maxlength="100" /></div>
          <div class="field"><label for="upazila">Upazila</label><input id="upazila" v-model.trim="form.upazila" maxlength="100" /></div>
          <div class="field full"><label for="address">Address</label><input id="address" v-model.trim="form.address_line" maxlength="300" /></div>
          <div class="field"><label for="emergencyName">Emergency contact name</label><input id="emergencyName" v-model.trim="form.emergency_contact_name" maxlength="120" /></div>
          <div class="field"><label for="emergencyPhone">Emergency contact phone</label><input id="emergencyPhone" v-model.trim="form.emergency_contact_phone" type="tel" maxlength="30" /></div>
        </div>
        <p v-if="error" class="error" role="alert">{{ error }}</p><div class="form-actions"><button type="submit" class="btn btn-primary" :disabled="busy">{{ busy ? "Saving…" : "Save profile" }}</button><span v-if="form.patient_number" class="patient-id">Patient reference: {{ form.patient_number }}</span></div>
      </form>
    </div>
  </div></section>
</template>
<script setup>
import { computed, onMounted, reactive, ref } from "vue"; import { useAuthStore } from "../store/auth";
const auth=useAuthStore();const busy=ref(false);const error=ref("");const saved=ref(false);
const form=reactive({full_name:"",email:"",phone_number:"",preferred_name:"",date_of_birth:"",sex_at_birth:"",preferred_language:"en",country_code:"BD",district:"",upazila:"",address_line:"",emergency_contact_name:"",emergency_contact_phone:"",patient_number:""});
const initials=computed(()=>String(form.full_name||auth.user?.full_name||"OH").split(/\s+/).slice(0,2).map(v=>v[0]).join("").toUpperCase());
async function load(){try{const data=await auth.getProfile();Object.assign(form,{...data,date_of_birth:data.date_of_birth||""});}catch(e){error.value=e?.response?.data?.detail||"Could not load your profile.";}}
onMounted(load);
async function save(){busy.value=true;error.value="";saved.value=false;try{const payload={...form};delete payload.email;delete payload.patient_number;payload.date_of_birth=payload.date_of_birth||null;payload.sex_at_birth=payload.sex_at_birth||null;await auth.saveProfile(payload);saved.value=true;}catch(e){error.value=e?.response?.data?.detail||"Could not save your profile.";}finally{busy.value=false;}}
</script>
<style scoped>
.profile-wrap{max-width:1180px}.page-head{max-width:690px;margin-bottom:34px}.page-head h1{font-size:2.2rem;margin:10px 0}.page-head p{line-height:1.7}.profile-grid{display:grid;grid-template-columns:260px 1fr;gap:20px}.account-side{padding:25px;display:flex;flex-direction:column;align-items:flex-start;gap:10px;height:max-content}.avatar{width:58px;height:58px;border-radius:18px;display:grid;place-items:center;background:linear-gradient(140deg,rgba(45,212,191,.2),rgba(56,189,248,.18));color:var(--teal-soft);font-weight:800;font-size:1.2rem}.account-side h2{font-size:1.1rem}.account-side p{font-size:.82rem;word-break:break-word}.account-status{font-size:.72rem;color:#6ee7b7}.side-link{margin-top:8px;color:var(--teal-soft);font-size:.84rem}.profile-form{padding:28px}.form-head{display:flex;justify-content:space-between;gap:12px;margin-bottom:22px}.form-head h2{font-size:1.15rem}.form-head p{font-size:.8rem;margin-top:5px}.saved{color:#6ee7b7;font-size:.8rem}.form-grid{display:grid;grid-template-columns:1fr 1fr;gap:17px}.field{display:flex;flex-direction:column;gap:7px}.field label{font-size:.8rem;color:var(--text-secondary)}.field input,.field select{width:100%}.field input:disabled{opacity:.55;cursor:not-allowed}.field.full{grid-column:1/-1}.form-actions{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-top:24px}.patient-id{font-size:.73rem;color:var(--text-muted)}.error{color:#fca5a5;font-size:.84rem;margin-top:16px}@media(max-width:850px){.profile-grid{grid-template-columns:1fr}.account-side{flex-direction:row;align-items:center;flex-wrap:wrap}.profile-form{padding:22px}}@media(max-width:560px){.form-grid{grid-template-columns:1fr}.field.full{grid-column:auto}}
</style>
