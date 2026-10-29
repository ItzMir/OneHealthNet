<template>
  <div class="vision section">
    <div class="container">
      <div class="section-head">
        <span class="eyebrow">Vision</span>
        <h1>One Health, <span class="gradient-text-animated">one prediction platform</span></h1>
        <p class="section-sub">
          Human, animal, and plant health are connected by shared environments and shared
          disease pathways. OneHealth-ML starts with people, then extends the same
          explainable framework to livestock and crops.
        </p>
      </div>

      <div class="timeline">
        <div class="timeline-item glass-panel">
          <div class="timeline-marker">01</div>
          <div>
            <h2>Human chronic disease screening</h2>
            <p>
              Seven-disease risk prediction from routine biomarker and questionnaire data,
              validated against NHANES. This is the platform today.
            </p>
            <span class="status-tag status-live">Live</span>
          </div>
        </div>

        <div class="timeline-item glass-panel">
          <div class="timeline-marker">02</div>
          <div>
            <h2>Livestock health monitoring</h2>
            <p>
              Adapting the same leakage-aware, explainable modeling approach to herd health
              data — early detection of metabolic and infectious disease risk in cattle,
              poultry, and swine using routine farm records.
            </p>
            <span class="status-tag status-planned">Planned</span>
          </div>
        </div>

        <div class="timeline-item glass-panel">
          <div class="timeline-marker">03</div>
          <div>
            <h2>Plant and crop disease prediction</h2>
            <p>
              Extending risk scoring to crop health using soil, weather, and imaging-derived
              features, closing the loop between human nutrition, animal health, and the
              plants that feed both.
            </p>
            <span class="status-tag status-planned">Planned</span>
          </div>
        </div>

        <div class="timeline-item glass-panel">
          <div class="timeline-marker">04</div>
          <div>
            <h2>Unified One Health platform</h2>
            <p>
              A single explainable-AI framework spanning human, animal, and plant health —
              surfacing shared environmental and metabolic risk signals across all three.
            </p>
            <span class="status-tag status-planned">Vision</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.section-head {
  max-width: 680px;
  margin-bottom: 48px;
}

.section-head h1 {
  font-size: 2.1rem;
  margin-top: 10px;
}

.section-sub {
  margin-top: 14px;
}

.timeline {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.timeline-item {
  display: flex;
  gap: 22px;
  padding: 28px;
  align-items: flex-start;
}

.timeline-marker {
  flex-shrink: 0;
  width: 46px;
  height: 46px;
  border-radius: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-family: var(--font-display);
  font-weight: 700;
  font-size: 0.9rem;
  background: linear-gradient(135deg, rgba(45, 212, 191, 0.18), rgba(167, 139, 250, 0.18));
  border: 1px solid var(--border-glass-strong);
  color: var(--teal-soft);
}

.timeline-item h2 {
  font-size: 1.15rem;
  margin-bottom: 8px;
}

.timeline-item p {
  font-size: 0.92rem;
  max-width: 620px;
}

.status-tag {
  display: inline-block;
  margin-top: 12px;
  padding: 4px 11px;
  border-radius: 999px;
  font-size: 0.72rem;
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.status-live {
  background: rgba(52, 211, 153, 0.15);
  color: var(--risk-low);
}

.status-planned {
  background: rgba(56, 189, 248, 0.12);
  color: var(--blue);
}
</style>
