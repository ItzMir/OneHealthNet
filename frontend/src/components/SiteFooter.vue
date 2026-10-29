<template>
  <footer class="footer">
    <div class="container footer-grid">
      <div class="footer-brand">
        <div class="brand-row">
          <span class="brand-mark" aria-hidden="true"></span>
          <span class="brand-text">OneHealth-ML</span>
        </div>
        <p class="tagline">Explainable multi-disease screening, built on routine health data.</p>
      </div>

      <div class="footer-col">
        <h4>Product</h4>
        <router-link to="/assessment">Assessment</router-link>
        <router-link to="/progress">Progress</router-link>
        <router-link to="/recommendations">Recommendations</router-link>
        <router-link to="/research">Research</router-link>
        <router-link to="/vision">Vision</router-link>
      </div>

      <div class="footer-col">
        <h4>Diseases</h4>
        <router-link to="/disease/diabetes">Diabetes</router-link>
        <router-link to="/disease/hypertension">Hypertension</router-link>
        <router-link to="/disease/cvd">Cardiovascular Disease</router-link>
        <router-link to="/disease/metabolic_syndrome">Metabolic Syndrome</router-link>
      </div>

      <div class="footer-col">
        <h4>Connect</h4>
        <div class="socials">
          <a href="#" aria-label="GitHub">GitHub</a>
          <a href="#" aria-label="LinkedIn">LinkedIn</a>
          <a href="#" aria-label="Twitter">Twitter</a>
        </div>
      </div>
    </div>

    <div class="container footer-bottom">
      <span>&copy; {{ year }} OneHealth-ML. Screening tool for research and education, not a medical diagnosis.</span>
      <div class="legal-links">
        <a href="#">Terms</a>
        <a href="#">Privacy</a>
      </div>
    </div>
  </footer>
</template>

<script setup>
const year = new Date().getFullYear();
</script>

<style scoped>
.footer {
  border-top: 1px solid var(--border-glass);
  padding: 56px 0 28px;
  margin-top: 60px;
}

.footer-grid {
  display: grid;
  grid-template-columns: 1.6fr 1fr 1fr 1fr;
  gap: 32px;
}

.brand-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.brand-mark {
  width: 22px;
  height: 22px;
  border-radius: 7px;
  background: conic-gradient(from 140deg, var(--teal), var(--blue), var(--violet), var(--teal));
}

.brand-text {
  font-family: var(--font-display);
  font-weight: 700;
  color: var(--text-primary);
}

.tagline {
  margin-top: 12px;
  font-size: 0.88rem;
  max-width: 260px;
}

.footer-col h4 {
  font-size: 0.78rem;
  color: var(--text-muted);
  font-weight: 600;
  margin-bottom: 14px;
}

.footer-col a {
  display: block;
  color: var(--text-secondary);
  font-size: 0.9rem;
  padding: 5px 0;
  transition: color 0.2s ease;
}

.footer-col a:hover {
  color: var(--teal-soft);
}

.socials {
  display: flex;
  flex-direction: column;
}

.footer-bottom {
  margin-top: 44px;
  padding-top: 22px;
  border-top: 1px solid var(--border-glass);
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  font-size: 0.8rem;
  color: var(--text-muted);
}

.legal-links {
  display: flex;
  gap: 18px;
}

@media (max-width: 780px) {
  .footer-grid {
    grid-template-columns: 1fr 1fr;
  }
}
</style>
