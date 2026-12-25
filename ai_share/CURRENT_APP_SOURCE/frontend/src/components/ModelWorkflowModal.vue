<template>
  <teleport to="body">
    <transition name="workflow-fade">
      <div v-if="open" class="workflow-backdrop" @click.self="canClose && emit('close')">
        <section class="workflow-modal" role="dialog" aria-modal="true" aria-labelledby="workflow-title">
          <header class="workflow-header">
            <div>
              <div class="workflow-kicker"><span class="live-dot" /> LIVE MODEL INFERENCE</div>
              <h2 id="workflow-title">How OneHealthNet is producing your result</h2>
              <p>
                This panel is connected to the actual OneHealthNet v3 inference request. Extend any stage to inspect the calculation used for this assessment.
              </p>
            </div>
            <button class="icon-btn" :disabled="!canClose" aria-label="Close model workflow" @click="emit('close')">×</button>
          </header>

          <div class="workflow-summary">
            <div class="summary-chip"><strong>{{ trace?.n_features ?? 104 }}</strong><span>input features</span></div>
            <div class="summary-chip"><strong>{{ trace?.n_diseases ?? 7 }}</strong><span>disease tasks</span></div>
            <div class="summary-chip"><strong>{{ (trace?.ensemble_seeds || [42, 123, 456, 789]).length }}</strong><span>model seeds</span></div>
            <div class="summary-chip"><strong>{{ totalTimeLabel }}</strong><span>total inference</span></div>
          </div>

          <div class="workflow-stages">
            <article
              v-for="(stage, index) in stageList"
              :key="stage.id"
              class="workflow-stage"
              :class="{ active: activeStage === index, complete: completedStage(index), dimmed: loading && index > activeStage }"
            >
              <div class="stage-rail">
                <div class="stage-node">{{ completedStage(index) ? '✓' : index + 1 }}</div>
                <div v-if="index < stageList.length - 1" class="stage-line" :class="{ filled: completedStage(index) }" />
              </div>

              <div class="stage-body">
                <div class="stage-head">
                  <div>
                    <div class="stage-eyebrow">STAGE {{ String(index + 1).padStart(2, '0') }}</div>
                    <h3>{{ stage.title }}</h3>
                    <p>{{ stage.subtitle }}</p>
                  </div>
                  <button class="extend-btn" :disabled="loading && index > activeStage" @click="toggle(index)">
                    <span>{{ expanded[index] ? 'Collapse' : 'Extend' }}</span>
                    <span class="chevron" :class="{ rotated: expanded[index] }">⌄</span>
                  </button>
                </div>

                <transition name="expand">
                  <div v-if="expanded[index]" class="stage-detail">
                    <!-- Stage 1: actual request → 104-feature vector -->
                    <template v-if="index === 0">
                      <div class="calc-grid">
                        <div><span>Canonical feature vector</span><strong>[1 × {{ trace?.n_features ?? 104 }}]</strong></div>
                        <div><span>User supplied</span><strong>{{ trace?.stages?.input?.supplied_raw_features ?? '—' }}</strong></div>
                        <div><span>Derived</span><strong>{{ trace?.stages?.input?.derived_features ?? '—' }}</strong></div>
                        <div><span>Missing → impute</span><strong>{{ trace?.stages?.input?.missing_before_imputation ?? '—' }}</strong></div>
                      </div>
                      <div class="formula-box">friendly form → NHANES crosswalk → 104-feature vector</div>
                      <div v-if="trace?.stages?.input?.supplied_examples?.length" class="mini-table-wrap">
                        <table><thead><tr><th>Code</th><th>Feature</th><th>Actual value</th></tr></thead><tbody>
                          <tr v-for="row in trace.stages.input.supplied_examples" :key="row.code"><td class="mono">{{ row.code }}</td><td>{{ row.name }}</td><td class="mono">{{ fmt(row.value, 4) }}</td></tr>
                        </tbody></table>
                      </div>
                      <p class="detail-note">The values in this table are the actual values converted from this assessment into the canonical model vector.</p>
                    </template>

                    <!-- Stage 2: exact disease masks -->
                    <template v-else-if="index === 1">
                      <div class="formula-box">{{ trace?.stages?.leakage?.formula }}</div>
                      <div class="leak-grid">
                        <div v-for="(count, disease) in (trace?.stages?.leakage?.counts_by_disease || {})" :key="disease" class="leak-item">
                          <span>{{ titleize(disease) }}</span><strong>{{ count }}</strong><small>masked features</small>
                        </div>
                      </div>
                      <p class="detail-note">The mask is disease-specific. A feature may exist in the shared vector but is replaced by the learned mask embedding for a disease head when it could leak the target label.</p>
                    </template>

                    <!-- Stage 3: exact median imputation -->
                    <template v-else-if="index === 2">
                      <div class="formula-box">x_imp[f] = x[f] if present else median_train[f]</div>
                      <div class="seed-grid">
                        <div v-for="seed in seeds" :key="seed" class="seed-block compact">
                          <div class="seed-title">Seed {{ seed }} · {{ trace?.stages?.preprocessing?.per_seed?.[String(seed)]?.missing_before_imputation ?? '—' }} missing before imputation</div>
                          <div class="mini-table-wrap">
                            <table><thead><tr><th>Feature</th><th>Raw</th><th>Train median</th><th>Post-impute</th></tr></thead><tbody>
                              <tr v-for="row in rowsForSeed(seed)" :key="row.code"><td><span class="mono">{{ row.code }}</span><small>{{ row.name }}</small></td><td class="mono">{{ fmt(row.raw, 5) }}</td><td class="mono">{{ fmt(row.median, 5) }}</td><td class="mono">{{ fmt(row.post_impute, 5) }}</td></tr>
                            </tbody></table>
                          </div>
                        </div>
                      </div>
                      <p class="detail-note">The medians above are loaded from the saved sklearn SimpleImputer artifacts used by the four deployed seeds.</p>
                    </template>

                    <!-- Stage 4: exact StandardScaler calculation -->
                    <template v-else-if="index === 3">
                      <div class="formula-box">z[f] = (x_imp[f] - mean_train[f]) / scale_train[f]</div>
                      <div class="seed-grid">
                        <div v-for="seed in seeds" :key="seed" class="seed-block compact">
                          <div class="seed-title">Seed {{ seed }} · feature transform</div>
                          <div class="mini-stats"><span>scaled mean <b>{{ fmt(trace?.stages?.preprocessing?.per_seed?.[String(seed)]?.scaled_mean, 5) }}</b></span><span>scaled std <b>{{ fmt(trace?.stages?.preprocessing?.per_seed?.[String(seed)]?.scaled_std, 5) }}</b></span></div>
                          <div class="mini-table-wrap">
                            <table><thead><tr><th>Feature</th><th>Post-impute</th><th>Mean</th><th>Scale</th><th>z-score</th></tr></thead><tbody>
                              <tr v-for="row in rowsForSeed(seed)" :key="row.code"><td><span class="mono">{{ row.code }}</span><small>{{ row.name }}</small></td><td class="mono">{{ fmt(row.post_impute, 5) }}</td><td class="mono">{{ fmt(row.mean, 5) }}</td><td class="mono">{{ fmt(row.scale, 5) }}</td><td class="mono prob">{{ fmt(row.scaled, 5) }}</td></tr>
                            </tbody></table>
                          </div>
                        </div>
                      </div>
                      <p class="detail-note">Each seed uses its own saved StandardScaler parameters. OneHealthNet receives the resulting 104-dimensional scaled vector.</p>
                    </template>

                    <!-- Stage 5: real architecture + actual seed logits/probabilities -->
                    <template v-else-if="index === 4">
                      <div class="arch-flow"><span>104 features</span><i>→</i><span>disease-specific tokens</span><i>→</i><span>96-d embeddings</span><i>→</i><span>2 transformer layers</span><i>→</i><span>7 logits</span></div>
                      <div class="model-stats">
                        <span><b>{{ trace?.architecture?.d_model }}</b> d_model</span>
                        <span><b>{{ trace?.architecture?.attention_heads }}</b> attention heads</span>
                        <span><b>{{ trace?.architecture?.encoder_layers }}</b> encoder layers</span>
                        <span><b>{{ trace?.architecture?.feed_forward }}</b> FFN width</span>
                      </div>
                      <div class="formula-box">token_f = x_f × W_f + b_f</div>
                      <div class="formula-box">Attention(Q,K,V) = softmax(QKᵀ / √d_head) V</div>
                      <div class="formula-box">pooled_d = MultiHeadAttention(q_d, H, H) → head_d(pooled_d) = logit_d</div>
                      <div class="shape-grid">
                        <div><span>Token tensor</span><strong>[1, 7, 104, 96]</strong></div>
                        <div><span>Encoder input</span><strong>[7, 104, 96]</strong></div>
                        <div><span>Pooled</span><strong>[1, 7, 96]</strong></div>
                        <div><span>Logits</span><strong>[1, 7]</strong></div>
                      </div>
                      <div class="mini-table-wrap">
                        <table><thead><tr><th>Disease</th><th v-for="seed in seeds" :key="seed">Seed {{ seed }}</th></tr></thead><tbody>
                          <tr v-for="row in (trace?.stages?.transformer?.actual_seed_outputs || [])" :key="row.disease">
                            <td>{{ row.name }}</td>
                            <td v-for="seed in seeds" :key="seed" class="mono">z={{ fmt(row.seeds[String(seed)]?.logit, 4) }}<br><span class="prob">p={{ fmt(row.seeds[String(seed)]?.probability, 4) }}</span></td>
                          </tr>
                        </tbody></table>
                      </div>
                      <p class="detail-note">The architecture and output numbers are from the four loaded OneHealthNet checkpoints. The full 104×104 attention matrices are not dumped into the browser because they are large; the logits and probabilities shown are the actual outputs for this request.</p>
                    </template>

                    <!-- Stage 6: exact ensemble arithmetic -->
                    <template v-else-if="index === 5">
                      <div class="formula-box">p_ensemble[d] = (p_42[d] + p_123[d] + p_456[d] + p_789[d]) / 4</div>
                      <div class="ensemble-cards">
                        <div v-for="row in (trace?.stages?.ensemble?.diseases || [])" :key="row.disease" class="ensemble-card">
                          <strong>{{ row.name }}</strong>
                          <div class="ensemble-math">({{ seedProbabilityValues(row).join(' + ') }}) / 4</div>
                          <div class="ensemble-final">= {{ fmt(row.ensemble_probability, 6) }}</div>
                        </div>
                      </div>
                    </template>

                    <!-- Stage 7: sigmoid + displayed result -->
                    <template v-else>
                      <div class="formula-box">p = 1 / (1 + exp(-logit))</div>
                      <div class="threshold-row"><span>Low <b>&lt; 0.20</b></span><span>Moderate <b>0.20–0.49</b></span><span>High <b>0.50–0.74</b></span><span>Very High <b>≥ 0.75</b></span></div>
                      <div class="risk-output-grid">
                        <div v-for="row in (trace?.stages?.risk_output?.results || [])" :key="row.disease" class="risk-output">
                          <div><strong>{{ row.name }}</strong><span>{{ pct(row.probability) }}</span></div>
                          <div class="output-bar"><span :style="{ width: `${Math.min(100, row.probability * 100)}%` }" /></div>
                          <small>{{ row.level }}</small>
                        </div>
                      </div>
                      <p class="detail-note">Final disease risk is the four-seed ensemble probability. The displayed percentage is rounded for readability; the backend keeps full floating-point precision until the risk is assigned.</p>
                    </template>
                  </div>
                </transition>
              </div>
            </article>
          </div>

          <footer class="workflow-footer">
            <div class="footer-note">
              <span class="footer-dot" />
              <span v-if="loading">Running the actual model request…</span>
              <span v-else-if="storeError">{{ storeError }}</span>
              <span v-else>Inference complete. The values above come from this assessment, not a demo calculation.</span>
            </div>
            <button class="btn btn-primary" :disabled="loading || !trace" @click="emit('continue')">
              {{ loading ? 'Analyzing…' : 'View my results →' }}
            </button>
          </footer>
        </section>
      </div>
    </transition>
  </teleport>
</template>

<script setup>
import { computed, reactive, ref, watch, onUnmounted } from 'vue';

const props = defineProps({
  open: Boolean,
  loading: Boolean,
  trace: { type: Object, default: null },
  results: { type: Array, default: () => [] },
  error: { type: String, default: '' },
});
const emit = defineEmits(['close', 'continue']);

const stageList = [
  { id: 'input', title: 'Input Vector', subtitle: 'Convert the web form into the model’s canonical 104-feature input.' },
  { id: 'leakage', title: 'Disease-Specific Leakage Control', subtitle: 'Prevent target-defining variables from entering the corresponding disease head.' },
  { id: 'impute', title: 'Median Imputation', subtitle: 'Fill missing canonical features with each seed’s saved training-time median.' },
  { id: 'scale', title: 'Standard Scaling', subtitle: 'Transform each feature using the seed-specific training mean and scale.' },
  { id: 'transformer', title: 'OneHealthNet Transformer', subtitle: 'Run disease-specific attention over 104 feature tokens and generate seven logits.' },
  { id: 'ensemble', title: '4-Seed Ensemble', subtitle: 'Average the four OneHealthNet probability vectors into one final prediction.' },
  { id: 'risk', title: 'Sigmoid + Risk Output', subtitle: 'Convert probabilities into the displayed four-level risk categories.' },
];

const expanded = reactive({ 0: true, 1: false, 2: false, 3: false, 4: false, 5: false, 6: false });
const activeStage = ref(0);
let progressTimer = null;

const seeds = computed(() => props.trace?.ensemble_seeds || [42, 123, 456, 789]);
const canClose = computed(() => !props.loading);
const storeError = computed(() => props.error || '');
const totalTimeLabel = computed(() => props.trace?.timings_ms?.total != null ? `${Number(props.trace.timings_ms.total).toFixed(0)} ms` : 'running');
const completedStage = (index) => props.trace ? true : index < activeStage.value;

function rowsForSeed(seed) {
  return props.trace?.stages?.preprocessing?.per_seed?.[String(seed)]?.examples || [];
}

function fmt(value, digits = 4) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
  return Number(value).toFixed(digits);
}

function pct(value) {
  return `${(Number(value) * 100).toFixed(2)}%`;
}

function titleize(value) {
  return value.replaceAll('_', ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

function seedProbabilityValues(row) {
  return seeds.value.map((seed) => fmt(row.seeds[String(seed)]?.probability, 4));
}

function toggle(index) {
  if (props.loading && index > activeStage.value) return;
  expanded[index] = !expanded[index];
}

function stopProgress() {
  if (progressTimer) {
    clearInterval(progressTimer);
    progressTimer = null;
  }
}

function startProgress() {
  stopProgress();
  activeStage.value = 0;
  progressTimer = setInterval(() => {
    if (!props.loading) {
      stopProgress();
      return;
    }
    if (activeStage.value < stageList.length - 1) activeStage.value += 1;
  }, 550);
}

watch(() => props.open, (open) => {
  if (!open) {
    stopProgress();
    return;
  }
  activeStage.value = 0;
  Object.keys(expanded).forEach((key) => expanded[key] = key === '0');
  if (props.loading) startProgress();
});

watch(() => props.loading, (loading) => {
  if (!props.open) return;
  if (loading) {
    startProgress();
  } else {
    stopProgress();
    activeStage.value = stageList.length;
    stageList.forEach((_, i) => expanded[i] = i === stageList.length - 1);
  }
});

onUnmounted(stopProgress);
</script>

<style scoped>
.workflow-backdrop{position:fixed;inset:0;z-index:2000;background:rgba(2,6,14,.74);backdrop-filter:blur(16px);display:flex;align-items:center;justify-content:center;padding:22px}
.workflow-modal{width:min(1080px,96vw);max-height:92vh;display:flex;flex-direction:column;background:linear-gradient(145deg,rgba(15,24,42,.98),rgba(8,14,27,.99));border:1px solid rgba(148,178,220,.22);border-radius:24px;box-shadow:0 28px 90px rgba(0,0,0,.55),0 0 70px rgba(45,212,191,.08);overflow:hidden;color:#eaf0fb}
.workflow-header{padding:26px 30px 18px;display:flex;justify-content:space-between;gap:22px;border-bottom:1px solid rgba(148,178,220,.12)}
.workflow-kicker{font:600 .68rem/1.2 var(--font-mono);letter-spacing:.12em;color:#5eead4;display:flex;align-items:center;gap:8px}.live-dot{width:7px;height:7px;border-radius:50%;background:#34d399;box-shadow:0 0 14px #34d399;animation:pulse 1.5s infinite}.workflow-header h2{margin:7px 0 6px;font-size:1.55rem}.workflow-header p{margin:0;max-width:760px;color:#aab4c9;font-size:.88rem}.icon-btn{border:1px solid rgba(148,178,220,.18);background:rgba(255,255,255,.03);color:#aab4c9;width:36px;height:36px;border-radius:12px;font-size:1.5rem;line-height:1}.icon-btn:not(:disabled):hover{color:#fff;border-color:rgba(148,178,220,.35)}
.workflow-summary{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;padding:14px 30px;background:rgba(255,255,255,.015);border-bottom:1px solid rgba(148,178,220,.10)}.summary-chip{padding:10px 12px;border:1px solid rgba(148,178,220,.11);border-radius:12px;background:rgba(255,255,255,.02);display:flex;justify-content:space-between;align-items:baseline;gap:8px}.summary-chip strong{font:700 .95rem var(--font-mono);color:#eaf0fb}.summary-chip span{font-size:.7rem;color:#6d7994}
.workflow-stages{overflow:auto;padding:18px 30px}.workflow-stage{display:grid;grid-template-columns:38px 1fr;gap:12px;transition:opacity .25s ease}.workflow-stage.dimmed{opacity:.38}.stage-rail{display:flex;align-items:center;flex-direction:column}.stage-node{width:30px;height:30px;border-radius:50%;display:flex;align-items:center;justify-content:center;font:700 .72rem var(--font-mono);border:1px solid rgba(148,178,220,.2);background:#0b1323;color:#6d7994}.workflow-stage.active .stage-node,.workflow-stage.complete .stage-node{border-color:rgba(45,212,191,.55);background:rgba(45,212,191,.12);color:#5eead4;box-shadow:0 0 18px rgba(45,212,191,.12)}.stage-line{width:1px;flex:1;min-height:32px;background:rgba(148,178,220,.12)}.stage-line.filled{background:linear-gradient(#2dd4bf,#38bdf8)}
.stage-body{padding-bottom:10px}.stage-head{width:100%;display:flex;justify-content:space-between;align-items:center;gap:16px;padding:2px 0 10px}.stage-eyebrow{font:600 .64rem var(--font-mono);letter-spacing:.11em;color:#6d7994}.stage-head h3{margin:2px 0 2px;font-size:1rem}.stage-head p{margin:0;color:#7f8ba4;font-size:.78rem}.extend-btn{display:flex;align-items:center;gap:6px;white-space:nowrap;border:1px solid rgba(148,178,220,.14);background:rgba(255,255,255,.025);color:#5eead4;border-radius:10px;padding:7px 10px;font-size:.7rem;cursor:pointer}.extend-btn:hover:not(:disabled){border-color:rgba(94,234,212,.4);background:rgba(45,212,191,.07)}.extend-btn:disabled{color:#56627a;cursor:default}.chevron{font-size:.95rem;transition:transform .2s}.chevron.rotated{transform:rotate(180deg)}
.stage-detail{border:1px solid rgba(148,178,220,.11);background:rgba(3,8,17,.35);border-radius:15px;padding:15px 16px;margin-bottom:8px}.calc-grid,.shape-grid,.model-stats{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}.calc-grid>div,.shape-grid>div{padding:10px;border-radius:11px;background:rgba(255,255,255,.025);border:1px solid rgba(148,178,220,.09)}.calc-grid span,.shape-grid span{display:block;font-size:.66rem;color:#6d7994}.calc-grid strong,.shape-grid strong{display:block;margin-top:3px;font:700 .86rem var(--font-mono);color:#eaf0fb}.formula-box{font:500 .72rem/1.6 var(--font-mono);color:#b8c7e0;background:rgba(45,212,191,.045);border-left:2px solid rgba(45,212,191,.45);padding:10px 12px;border-radius:8px;margin:8px 0;overflow:auto}.mini-table-wrap{overflow:auto;margin-top:9px;border:1px solid rgba(148,178,220,.08);border-radius:10px}table{width:100%;border-collapse:collapse;min-width:640px}th,td{padding:8px 10px;border-bottom:1px solid rgba(148,178,220,.08);font-size:.7rem;text-align:left}th{color:#6d7994;text-transform:uppercase;letter-spacing:.05em;font-size:.6rem}tr:last-child td{border-bottom:0}.mono{font-family:var(--font-mono)}td small{display:block;color:#6d7994;margin-top:1px}.detail-note{margin:10px 0 0;color:#77839b;font-size:.72rem}.leak-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}.leak-item{padding:9px;border:1px solid rgba(148,178,220,.08);border-radius:10px}.leak-item span{display:block;font-size:.68rem}.leak-item strong{display:block;font:700 1rem var(--font-mono);color:#fbbf24}.leak-item small{color:#6d7994}.seed-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}.seed-block{padding:9px;border:1px solid rgba(148,178,220,.08);border-radius:11px}.seed-block.compact{background:rgba(255,255,255,.012)}.seed-title{font:600 .72rem var(--font-mono);color:#5eead4}.mini-stats{display:flex;gap:16px;color:#6d7994;font-size:.67rem;margin:5px 0}.mini-stats b{color:#b8c7e0;font-family:var(--font-mono)}.arch-flow{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:center;margin-bottom:10px}.arch-flow span{padding:8px 9px;border:1px solid rgba(148,178,220,.12);border-radius:999px;background:rgba(255,255,255,.025);font:600 .68rem var(--font-mono);color:#b8c7e0}.arch-flow i{color:#5eead4;font-style:normal}.model-stats{margin:10px 0}.model-stats span{font-size:.7rem;color:#6d7994;padding:8px}.model-stats b{color:#eaf0fb;font-family:var(--font-mono)}.prob{color:#5eead4}.ensemble-cards{display:grid;grid-template-columns:repeat(2,1fr);gap:8px}.ensemble-card{padding:10px;border:1px solid rgba(148,178,220,.09);border-radius:11px}.ensemble-card strong{font-size:.72rem}.ensemble-math{margin-top:5px;font:500 .69rem var(--font-mono);color:#8f9bb3;white-space:nowrap;overflow:auto}.ensemble-final{margin-top:4px;font:700 .9rem var(--font-mono);color:#5eead4}.threshold-row{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin:9px 0}.threshold-row span{padding:8px;border-radius:9px;background:rgba(255,255,255,.025);font-size:.68rem;color:#7f8ba4}.threshold-row b{display:block;margin-top:2px;color:#b8c7e0;font-family:var(--font-mono)}.risk-output-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:9px}.risk-output{padding:9px 10px;border:1px solid rgba(148,178,220,.09);border-radius:11px}.risk-output>div:first-child{display:flex;justify-content:space-between;gap:8px;font-size:.72rem}.risk-output>div:first-child span{font:700 .72rem var(--font-mono);color:#5eead4}.output-bar{height:5px;background:rgba(148,178,220,.11);border-radius:99px;overflow:hidden;margin:7px 0}.output-bar span{display:block;height:100%;background:linear-gradient(90deg,#2dd4bf,#38bdf8,#a78bfa);border-radius:inherit}.risk-output small{color:#8f9bb3;font-size:.64rem}
.workflow-footer{display:flex;justify-content:space-between;align-items:center;gap:14px;padding:15px 30px;border-top:1px solid rgba(148,178,220,.12);background:rgba(255,255,255,.015)}.footer-note{display:flex;align-items:center;gap:8px;color:#7f8ba4;font-size:.73rem}.footer-dot{width:6px;height:6px;border-radius:50%;background:#5eead4}.btn{border:0;border-radius:10px;padding:10px 15px;font-weight:700;cursor:pointer}.btn-primary{background:linear-gradient(120deg,#2dd4bf,#38bdf8);color:#04141a}.btn-primary:disabled{opacity:.45;cursor:default}
.expand-enter-active,.expand-leave-active{transition:opacity .22s ease,transform .22s ease}.expand-enter-from,.expand-leave-to{opacity:0;transform:translateY(-5px)}.workflow-fade-enter-active,.workflow-fade-leave-active{transition:opacity .2s ease}.workflow-fade-enter-from,.workflow-fade-leave-to{opacity:0}@keyframes spin{to{transform:rotate(360deg)}}@keyframes pulse{50%{opacity:.35;transform:scale(.82)}}
@media(max-width:760px){.workflow-summary{grid-template-columns:repeat(2,1fr)}.calc-grid,.shape-grid,.model-stats,.leak-grid,.threshold-row{grid-template-columns:repeat(2,1fr)}.seed-grid{grid-template-columns:1fr}.workflow-header{padding:20px}.workflow-stages{padding:16px 20px}.workflow-footer{padding:14px 20px;align-items:flex-start;flex-direction:column}.workflow-modal{max-height:95vh}.ensemble-cards,.risk-output-grid{grid-template-columns:1fr}}
</style>
