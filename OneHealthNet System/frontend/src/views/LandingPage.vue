<template>
  <div class="landing">
    <section class="hero">
      <div class="hero-glow" aria-hidden="true"></div>
      <div class="container hero-inner">
        <span class="eyebrow">Seven diseases. One panel of routine health data.</span>
        <h1 class="hero-title">
          See what your labs are <span class="gradient-text-animated">quietly telling you.</span>
        </h1>
        <p class="hero-sub">
          OneHealth-ML screens for diabetes, hypertension, kidney disease, dyslipidemia,
          cardiovascular disease, metabolic syndrome, and liver disease from a single
          assessment — then provides model-sensitivity indicators to help interpret each risk score.
        </p>
        <div class="hero-actions">
          <router-link to="/assessment" class="btn btn-primary">Start your assessment</router-link>
          <router-link to="/research" class="btn btn-ghost">See the research</router-link>
        </div>
        <HeroVisual />
      </div>
    </section>

    <div class="marquee-wrap">
      <div class="marquee-track">
        <span v-for="n in 2" :key="n" class="marquee-set">
          <span v-for="d in diseaseNames" :key="d" class="marquee-item">{{ d }}</span>
        </span>
      </div>
    </div>

    <section class="section stats-section">
      <div class="container stats-grid">
        <StatCounter :target="7" label="Chronic diseases screened" />
        <StatCounter :target="22" label="NHANES data components used" />
        <StatCounter :target="83" suffix="%" label="Mean AUROC on NHANES 2021–2023" />
        <StatCounter :target="6" label="Model families compared per disease" />
      </div>
    </section>

    <section class="section diseases-section">
      <div class="container">
        <div class="section-head">
          <span class="eyebrow">What we screen for</span>
          <h2>Seven conditions, evaluated together</h2>
          <p class="section-sub">
            These diseases share overlapping metabolic pathways and frequently co-occur —
            screening for them together catches patterns a single test would miss.
          </p>
        </div>
        <div class="disease-grid">
          <TiltCard v-for="d in diseases" :key="d.id">
            <DiseaseCard :disease="d" />
          </TiltCard>
        </div>
      </div>
    </section>

    <section class="section bento-section">
      <div class="container">
        <div class="section-head">
          <span class="eyebrow">Why screen for all seven at once</span>
          <h2>One shared root, seven different faces</h2>
        </div>
        <div class="bento-grid">
          <div class="bento-card bento-large glass-panel glass-panel--hover">
            <span class="bento-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><path d="M8 12h2l1.5-4 2 8 1.5-4h1"/></svg>
            </span>
            <h3>Shared metabolic pathways</h3>
            <p>
              Insulin resistance, chronic inflammation, and abdominal fat distribution quietly
              connect diabetes, hypertension, dyslipidemia, and liver disease. A single blood
              draw carries signal for all four at once — most single-disease tools miss that
              overlap entirely.
            </p>
          </div>
          <div class="bento-card glass-panel glass-panel--hover">
            <span class="bento-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 2a10 10 0 1 0 10 10"/><path d="M12 2v10l7 3"/></svg>
            </span>
            <h3>Early, before symptoms</h3>
            <p>Most of these conditions cause no symptoms for years. Screening on routine labs catches them while lifestyle changes still work best.</p>
          </div>
          <div class="bento-card glass-panel glass-panel--hover">
            <span class="bento-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 19V5m0 14h16M4 19l5-6 4 3 6-8"/></svg>
            </span>
            <h3>Explained, not just scored</h3>
            <p>Every risk score comes with the specific factors driving it — so "why" is never a black box.</p>
          </div>
          <div class="bento-card glass-panel glass-panel--hover">
            <span class="bento-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>
            </span>
            <h3>Leakage-checked by design</h3>
            <p>No model ever sees the lab values used to define its own label — so scores reflect genuine early risk, not a restated diagnosis.</p>
          </div>
        </div>
      </div>
    </section>

    <section class="section how-section">
      <div class="container">
        <div class="section-head">
          <span class="eyebrow">How it works</span>
          <h2>From input to explanation in one pass</h2>
        </div>
        <div class="how-grid">
          <div class="how-card glass-panel glass-panel--hover">
            <span class="how-number">01</span>
            <h3>Enter your data</h3>
            <p>Demographics, body measurements, vitals, and labs you likely already have from a recent checkup — or upload a report and let us pull the values out for you.</p>
          </div>
          <div class="how-card glass-panel glass-panel--hover">
            <span class="how-number">02</span>
            <h3>Models trained per disease</h3>
            <p>Each disease has its own model, trained only on features that don't leak its own diagnostic criteria.</p>
          </div>
          <div class="how-card glass-panel glass-panel--hover">
            <span class="how-number">03</span>
            <h3>Get a risk score and why</h3>
            <p>See a 0-100% risk gauge per disease, plus the specific factors pushing that number up or down.</p>
          </div>
        </div>
      </div>
    </section>

    <section class="section cta-section">
      <div class="container cta-panel glass-panel">
        <div class="cta-glow" aria-hidden="true"></div>
        <h2>Ready to see your seven-disease profile?</h2>
        <p>Takes about three minutes. Your data stays in this session.</p>
        <router-link to="/assessment" class="btn btn-primary">Start your assessment</router-link>
      </div>
    </section>
  </div>
</template>

<script setup>
import { onMounted, ref } from "vue";

import { fetchDiseases } from "../api/client";
import DiseaseCard from "../components/DiseaseCard.vue";
import HeroVisual from "../components/HeroVisual.vue";
import StatCounter from "../components/StatCounter.vue";
import TiltCard from "../components/TiltCard.vue";

const diseases = ref([]);
const diseaseNames = [
  "Diabetes", "Hypertension", "Chronic Kidney Disease", "Dyslipidemia",
  "Cardiovascular Disease", "Metabolic Syndrome", "Liver Disease / NAFLD",
];

onMounted(async () => {
  diseases.value = await fetchDiseases();
});
</script>

<style scoped>
.hero {
  position: relative;
  padding: 84px 0 20px;
  overflow: hidden;
}

.hero-glow {
  position: absolute;
  top: -240px;
  left: 50%;
  transform: translateX(-50%);
  width: 900px;
  height: 640px;
  background: radial-gradient(ellipse at center, rgba(45, 212, 191, 0.16), rgba(167, 139, 250, 0.1) 45%, transparent 70%);
  filter: blur(10px);
  pointer-events: none;
}

.hero-inner {
  position: relative;
  max-width: 760px;
}

.hero-title {
  font-size: clamp(2.4rem, 5vw, 3.6rem);
  margin-top: 18px;
}

.hero-sub {
  margin-top: 22px;
  font-size: 1.08rem;
  max-width: 620px;
}

.hero-actions {
  margin-top: 34px;
  display: flex;
  gap: 14px;
  flex-wrap: wrap;
}

.marquee-wrap {
  overflow: hidden;
  border-top: 1px solid var(--border-glass);
  border-bottom: 1px solid var(--border-glass);
  padding: 18px 0;
  mask-image: linear-gradient(90deg, transparent, black 10%, black 90%, transparent);
}

.marquee-track {
  display: flex;
  width: max-content;
  animation: marquee 26s linear infinite;
}

.marquee-set {
  display: flex;
}

.marquee-item {
  font-family: var(--font-mono);
  font-size: 0.82rem;
  color: var(--text-muted);
  padding: 0 26px;
  white-space: nowrap;
  position: relative;
}

.marquee-item::after {
  content: "•";
  position: absolute;
  right: -3px;
  color: var(--teal-soft);
}

@keyframes marquee {
  from {
    transform: translateX(0);
  }
  to {
    transform: translateX(-50%);
  }
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 20px;
  padding: 34px 0;
}

.section-head {
  max-width: 620px;
  margin-bottom: 44px;
}

.section-head h2 {
  font-size: 2rem;
  margin-top: 12px;
}

.section-sub {
  margin-top: 14px;
}

.disease-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 18px;
}

.bento-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  grid-template-rows: auto auto;
  gap: 18px;
}

.bento-large {
  grid-column: span 2;
  grid-row: span 2;
}

.bento-card {
  padding: 28px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.bento-icon {
  width: 42px;
  height: 42px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--teal-soft);
  background: linear-gradient(135deg, rgba(45, 212, 191, 0.14), rgba(167, 139, 250, 0.14));
  border: 1px solid var(--border-glass-strong);
}

.bento-card h3 {
  font-size: 1.1rem;
}

.bento-card p {
  font-size: 0.9rem;
}

.how-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 20px;
}

.how-card {
  padding: 28px;
  position: relative;
}

.how-number {
  font-family: var(--font-display);
  font-size: 1.6rem;
  font-weight: 700;
  color: transparent;
  -webkit-text-stroke: 1px var(--border-glass-strong);
  display: block;
  margin-bottom: 10px;
}

.how-card h3 {
  font-size: 1.1rem;
  margin-bottom: 10px;
}

.how-card p {
  font-size: 0.9rem;
}

.cta-panel {
  position: relative;
  padding: 56px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
  overflow: hidden;
}

.cta-glow {
  position: absolute;
  inset: -40% -10%;
  background: radial-gradient(ellipse at 30% 20%, rgba(45, 212, 191, 0.16), transparent 55%),
    radial-gradient(ellipse at 80% 80%, rgba(167, 139, 250, 0.16), transparent 55%);
  pointer-events: none;
}

.cta-panel h2 {
  font-size: 1.8rem;
  position: relative;
}

.cta-panel p {
  position: relative;
}

.cta-panel .btn {
  margin-top: 10px;
  position: relative;
}

@media (max-width: 980px) {
  .stats-grid,
  .disease-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  .how-grid {
    grid-template-columns: 1fr;
  }
  .bento-grid {
    grid-template-columns: 1fr 1fr;
  }
  .bento-large {
    grid-column: span 2;
    grid-row: span 1;
  }
}

@media (max-width: 560px) {
  .stats-grid,
  .disease-grid,
  .bento-grid {
    grid-template-columns: 1fr;
  }
  .bento-large {
    grid-column: span 1;
  }
}
</style>
