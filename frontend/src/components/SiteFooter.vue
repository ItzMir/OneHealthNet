
<template>
  <footer class="footer">
    <div class="container footer-grid">
      <!-- Brand -->
      <div class="footer-brand">
        <div class="brand-row">
          <span class="brand-mark" aria-hidden="true"></span>
          <span class="brand-text">OneHealth-ML</span>
        </div>

        <p class="tagline">
          Multi-disease risk screening, built on routine health data.
        </p>
      </div>

      <!-- Product Navigation -->
      <div class="footer-col">
        <h4>Product</h4>
        <router-link to="/assessment">Assessment</router-link>
        <router-link to="/progress">Progress</router-link>
        <router-link to="/recommendations">Recommendations</router-link>
        <router-link to="/research">Research</router-link>
        <router-link to="/vision">Vision</router-link>
        <router-link to="/docs">Technical Documentation</router-link>
      </div>

      <!-- Disease Navigation -->
      <div class="footer-col">
        <h4>Diseases</h4>
        <router-link to="/disease/diabetes">Diabetes</router-link>
        <router-link to="/disease/hypertension">Hypertension</router-link>
        <router-link to="/disease/ckd">Chronic Kidney Disease</router-link>
        <router-link to="/disease/dyslipidemia">Dyslipidemia</router-link>
        <router-link to="/disease/cvd">Cardiovascular Disease</router-link>
        <router-link to="/disease/metabolic_syndrome">Metabolic Syndrome</router-link>
        <router-link to="/disease/liver_disease">Liver Disease</router-link>
      </div>

      <!-- External Links -->
      <div class="footer-col">
        <h4>Connect</h4>

        <div class="socials">
          <a
            href="https://github.com/ItzMir/OneHealthNet"
            target="_blank"
            rel="noopener noreferrer"
          >
            Web Application
          </a>

          <a
            href="https://github.com/ItzMir/OneHealth-ML"
            target="_blank"
            rel="noopener noreferrer"
          >
            ML Research Repository
          </a>
        </div>
      </div>
    </div>

    <!-- Footer Bottom -->
    <div class="container footer-bottom">
      <span>
        &copy; {{ year }} OneHealth-ML.
        Research-stage screening tool for education and early risk awareness,
        not a medical diagnosis.
      </span>

      <div class="legal-links">
        <router-link to="/docs">Technical Documentation</router-link>
        <router-link to="/research">Research & Evaluation</router-link>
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
  grid-template-columns: 1.6fr 1fr 1.2fr 1fr;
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
  background: conic-gradient(
    from 140deg,
    var(--teal),
    var(--blue),
    var(--violet),
    var(--teal)
  );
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
  line-height: 1.6;
  color: var(--text-secondary);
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
  text-decoration: none;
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
  align-items: flex-start;
  flex-wrap: wrap;
  gap: 14px;
  font-size: 0.8rem;
  color: var(--text-muted);
  line-height: 1.6;
}

.footer-bottom > span {
  max-width: 600px;
}

.legal-links {
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
}

.legal-links a {
  color: var(--text-secondary);
  text-decoration: none;
  transition: color 0.2s ease;
}

.legal-links a:hover {
  color: var(--teal-soft);
}

@media (max-width: 1000px) {
  .footer-grid {
    grid-template-columns: repeat(2, 1fr);
    gap: 30px;
  }
}

@media (max-width: 520px) {
  .footer {
    padding: 40px 0 24px;
  }

  .footer-grid {
    grid-template-columns: 1fr 1fr;
    gap: 26px 18px;
  }

  .footer-brand {
    grid-column: 1 / -1;
  }

  .footer-bottom {
    flex-direction: column;
    margin-top: 30px;
  }

  .legal-links {
    gap: 14px;
  }
}
</style>
