<template>
  <footer class="footer">
    <div class="container footer-grid">
      <div class="footer-brand">
        <div class="brand-row"><span class="brand-mark" aria-hidden="true"></span><span class="brand-text">OneHealthNet</span></div>
        <p class="tagline">Understand your health information. Prepare for a better conversation with your healthcare professional.</p>
      </div>
      <div class="footer-col"><h4>Explore</h4><router-link to="/">Home</router-link><router-link to="/how-it-works">How it works</router-link><router-link to="/assessment">Health assessment</router-link></div>
      <div class="footer-col"><h4>Your health space</h4><router-link to="/progress">Progress history</router-link><router-link to="/recommendations">Appointment preparation</router-link><router-link to="/profile">Profile</router-link><router-link to="/settings">Settings</router-link></div>
      <div class="footer-col"><h4>OneHealthNet</h4><span class="footer-note">A Bangladesh-first health-screening and patient-preparation platform in development.</span></div>
    </div>
    <div class="container footer-bottom"><span>© {{ year }} OneHealthNet. Screening support and patient preparation — not a diagnosis or a replacement for professional healthcare.</span><span>Bangladesh-first · Human-reviewed care</span></div>
  </footer>
</template>
<script setup>
const year = new Date().getFullYear();
</script>
<style scoped>
.footer{border-top:1px solid var(--border-glass);padding:48px 0 24px;margin-top:56px}.footer-grid{display:grid;grid-template-columns:1.7fr 1fr 1.2fr 1fr;gap:28px}.brand-row{display:flex;align-items:center;gap:10px}.brand-mark{width:23px;height:23px;border-radius:7px;background:linear-gradient(140deg,var(--teal),var(--blue),var(--violet))}.brand-text{font-family:var(--font-display);font-weight:800;color:var(--text-primary)}.tagline{margin-top:12px;max-width:300px;font-size:.88rem}.footer-col h4{font-size:.8rem;color:var(--text-muted);margin-bottom:12px}.footer-col a{display:block;padding:5px 0;font-size:.88rem;color:var(--text-secondary)}.footer-col a:hover{color:var(--teal-soft)}.footer-note{display:block;max-width:250px;font-size:.84rem;color:var(--text-muted);line-height:1.6}.footer-bottom{display:flex;justify-content:space-between;gap:18px;flex-wrap:wrap;border-top:1px solid var(--border-glass);margin-top:32px;padding-top:18px;font-size:.75rem;color:var(--text-muted)}@media(max-width:860px){.footer-grid{grid-template-columns:1fr 1fr}}@media(max-width:560px){.footer-grid{grid-template-columns:1fr}}
</style>
