<template>
  <div class="docs-page section">
    <div class="container">
      <header class="docs-hero">
        <span class="eyebrow">OneHealthNet · Technical Documentation</span>
        <h1>Built on evidence.<br /><span>Designed for early warning.</span></h1>
        <p>
          An end-to-end research-stage multi-disease risk-screening
          system powered by a custom multi-task transformer.
        </p>
        <div class="hero-actions">
          <router-link to="/assessment" class="btn btn-primary">
            Try the assessment
          </router-link>
          <router-link to="/research" class="btn btn-ghost">
            Research and metrics
          </router-link>
          <router-link to="/assistant" class="btn btn-ghost">
            <span aria-hidden="true">✦</span> Ask the research assistant
          </router-link>
        </div>
      </header>

      <div class="notice">
        <strong>Research-stage system</strong>
        <p>
          OneHealthNet provides screening-oriented risk estimates,
          not medical diagnoses. It has not been clinically validated
          or validated for use in Bangladesh.
        </p>
      </div>

      <section class="stats" aria-label="Project at a glance">
        <article><strong>104</strong><span>Input features</span></article>
        <article><strong>7</strong><span>Disease predictions</span></article>
        <article><strong>4</strong><span>Ensemble seeds</span></article>
        <article><strong>96</strong><span>Transformer dimensions</span></article>
      </section>

      <nav class="contents" aria-label="Documentation contents">
        <strong>Explore the documentation</strong>
        <div>
          <a href="#overview">Overview</a>
          <a href="#architecture">Architecture</a>
          <a href="#model">Machine learning</a>
          <a href="#data">Data and targets</a>
          <a href="#evaluation">Evaluation</a>
          <a href="#api">API</a>
          <a href="#assistant">AI assistant</a>
          <a href="#safety">Safety</a>
          <a href="#data-handling">Data handling</a>
          <a href="#limitations">Limitations</a>
        </div>
      </nav>

      <section id="overview" class="doc-section">
        <span class="eyebrow">01 · Overview</span>
        <h2>One check-up. Seven risk estimates.</h2>
        <p>
          OneHealthNet explores whether routinely collected health
          information can support simultaneous risk screening across
          multiple interconnected chronic diseases.
        </p>
        <div class="disease-grid">
          <article v-for="d in diseases" :key="d">
            {{ d }}
          </article>
        </div>
      </section>

      <section id="architecture" class="doc-section">
        <span class="eyebrow">02 · System architecture</span>
        <h2>From health information to seven predictions</h2>
        <p>
          The application separates user interaction, API processing,
          preprocessing and neural inference.
        </p>
        <div class="architecture">
          <article v-for="(stage, i) in stages" :key="stage.title">
            <span>STEP {{ String(i + 1).padStart(2, "0") }}</span>
            <h3>{{ stage.title }}</h3>
            <p>{{ stage.description }}</p>
          </article>
        </div>
        <p class="small-note">
          The four model seeds have separate saved imputers and scalers.
          Each produces seven probabilities; the final predictions are
          calculated by averaging the four probability vectors.
        </p>
      </section>

      <section id="model" class="doc-section">
        <span class="eyebrow">03 · Machine learning</span>
        <h2>OneHealth-Net v3</h2>
        <p>
          A custom multi-task transformer with disease-specific
          leakage masks and prediction heads.
        </p>
        <div class="technical-grid">
          <article>
            <h3>Feature tokenizer</h3>
            <p>Per-feature affine projection into a 96-dimensional representation.</p>
          </article>
          <article>
            <h3>Leakage control</h3>
            <p>
              Disease-specific masks prevent target-defining variables
              from being used in the corresponding disease prediction
              pathway before transformer attention.
            </p>
          </article>
          <article>
            <h3>Transformer encoder</h3>
            <p>Two shared encoder layers, six attention heads and a feed-forward width of 384.</p>
          </article>
          <article>
            <h3>Disease-specific pooling</h3>
            <p>Seven learned disease queries attend to their corresponding masked representations.</p>
          </article>
          <article>
            <h3>Prediction heads</h3>
            <p>Seven binary prediction heads produce one logit per disease.</p>
          </article>
          <article>
            <h3>Four-seed ensemble</h3>
            <p>Checkpoints trained with seeds 42, 123, 456 and 789 are averaged at inference.</p>
          </article>
        </div>
      </section>

      <section id="data" class="doc-section">
        <span class="eyebrow">04 · Data and targets</span>
        <h2>Public survey data</h2>
        <p>
          The project uses public, de-identified data from the
          US National Health and Nutrition Examination Survey
          (NHANES), covering demographic, examination, laboratory
          and questionnaire information.
        </p>
        <div class="technical-grid">
          <article>
            <h3>Feature harmonisation</h3>
            <p>A canonical 104-feature input order maps the web assessment fields to the model's NHANES variables.</p>
          </article>
          <article>
            <h3>Preprocessing</h3>
            <p>Each ensemble seed uses its own saved training-time median imputer and StandardScaler.</p>
          </article>
          <article>
            <h3>Operational labels</h3>
            <p>Seven binary research targets are derived using the project's documented survey-based rules.</p>
          </article>
          <article>
            <h3>Research evidence</h3>
            <p>
              Guideline and literature sources inform the research label
              definitions and related graph-based experiments. These
              experiments are distinct from the deployed transformer
              inference pipeline.
            </p>
          </article>
        </div>
        <p class="small-note">
          Exact training-cohort provenance for the deployed checkpoints
          should be reconciled against the latest experiment manifests.
          The later NHANES 2021–2023 cohort was consulted during development
          and is not an untouched independent confirmation set.
        </p>
      </section>

      <section id="evaluation" class="doc-section">
        <span class="eyebrow">05 · Model evaluation</span>
        <h2>Reported deployment metrics</h2>
        <p>
          The following metrics are recorded in the deployed
          inference service for the NHANES 2021–2023 evaluation cohort.
        </p>
        <div class="metrics-wrap">
          <table>
            <thead>
              <tr>
                <th>Disease</th>
                <th>AUROC</th>
                <th>AUPRC</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="m in metrics" :key="m.name">
                <td>{{ m.name }}</td>
                <td>{{ m.auroc }}</td>
                <td>{{ m.auprc }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="small-note">
          These are retrospective evaluation figures, not clinical
          validation results. The cohort was consulted during development
          and is not an untouched independent confirmation set.
          AUROC measures ranking discrimination; AUPRC summarises
          precision-recall performance and is sensitive to class prevalence.
        </p>
      </section>

      <section id="api" class="doc-section">
        <span class="eyebrow">06 · Developer interface</span>
        <h2>REST API</h2>
        <p>The FastAPI backend exposes the following endpoints:</p>
        <div class="endpoint-list">
          <article><code>GET /api/health</code><span>Backend and model health</span></article>
          <article><code>GET /api/diseases</code><span>Seven disease definitions</span></article>
          <article><code>GET /api/diseases/{id}</code><span>Individual disease information</span></article>
          <article><code>GET /api/research/metrics</code><span>Recorded evaluation metrics</span></article>
          <article><code>POST /api/predict</code><span>Seven risk predictions</span></article>
          <article><code>POST /api/extract-document</code><span>Laboratory document extraction</span></article>
          <article><code>POST /api/research-assistant/ask</code><span>Documentation-grounded research question answering</span></article>
        </div>
        <p class="small-note">
          Prediction requests accept the friendly assessment fields.
          The backend maps available values to the canonical 104-feature
          vector and applies the saved preprocessing artifacts.
        </p>
      </section>

      <section id="assistant" class="doc-section">
        <span class="eyebrow">07 · Generative AI feature</span>
        <h2>OneHealthNet Research Assistant</h2>
        <p>
          The optional research assistant answers questions about the
          project's documented architecture, data, evaluation and
          limitations. It is separate from the disease-risk prediction
          pipeline: Gemini does not generate, change or interpret the
          seven model predictions.
        </p>
        <div class="technical-grid">
          <article>
            <h3>Retrieval step</h3>
            <p>
              The backend searches a curated project knowledge base
              using lightweight keyword-overlap retrieval and selects
              relevant documentation passages for the question.
            </p>
          </article>
          <article>
            <h3>LLM response</h3>
            <p>
              The retrieved passages and user's question are sent from
              the FastAPI backend to the configured Google Gemini model
              to generate a grounded response.
            </p>
          </article>
          <article>
            <h3>Source transparency</h3>
            <p>
              The response includes the titles of the documentation
              sections retrieved by the backend. These are retrieval
              references, not independent external citations.
            </p>
          </article>
          <article>
            <h3>Feature boundary</h3>
            <p>
              The assistant is intended for project and research
              documentation questions. It is not a medical chatbot,
              diagnostic service or treatment recommender.
            </p>
          </article>
        </div>
        <p class="small-note">
          Retrieval is currently lexical and based on a small curated
          knowledge base. It does not use a vector database, embeddings,
          external web search or patient records.
        </p>
        <div class="section-actions">
          <router-link to="/assistant" class="btn btn-primary">
            Open Research Assistant
          </router-link>
        </div>
      </section>

      <section id="safety" class="doc-section">
        <span class="eyebrow">08 · Safety and responsible use</span>
        <h2>Human review remains essential</h2>
        <div class="technical-grid">
          <article>
            <h3>Input validation</h3>
            <p>Structured API schemas constrain supported input types and selected ranges.</p>
          </article>
          <article>
            <h3>Document confirmation</h3>
            <p>Extracted laboratory values are previewed for human confirmation before application.</p>
          </article>
          <article>
            <h3>Target-specific masking</h3>
            <p>Deployed checkpoints use disease-specific leakage masks.</p>
          </article>
          <article>
            <h3>Non-diagnostic outputs</h3>
            <p>Risk scores are research-stage screening estimates, not diagnoses or treatment recommendations.</p>
          </article>
          <article>
            <h3>Model-sensitivity indicators</h3>
            <p>
              Gradient-times-standardized-input signals provide a
              lightweight view of model sensitivity. They are not
              causal effects, SHAP values or proof of feature importance.
            </p>
          </article>
          <article>
            <h3>Assistant boundaries</h3>
            <p>
              The research assistant is instructed to use project
              documentation and decline personal medical advice.
              Its generated answers can still be wrong and need review.
            </p>
          </article>
        </div>
      </section>

      <section id="data-handling" class="doc-section">
        <span class="eyebrow">09 · Data handling and demo privacy</span>
        <h2>Use synthetic information in the public demo</h2>
        <div class="technical-grid">
          <article>
            <h3>Assessment data</h3>
            <p>
              The application does not provide user accounts or a
              server-side patient database. Assessment information is
              used by the application to request predictions. Progress
              history and action items are stored locally in the browser.
            </p>
          </article>
          <article>
            <h3>Research assistant questions</h3>
            <p>
              Questions entered in the research assistant are sent to
              the backend together with retrieved project-documentation
              passages, then forwarded to Google Gemini. Do not enter
              names, contact details, patient records or personal
              health information.
            </p>
          </article>
          <article>
            <h3>Public demo access</h3>
            <p>
              The current demo backend does not require user
              authentication and its CORS configuration allows requests
              from any origin. Treat the demo as publicly accessible.
              Use synthetic inputs only.
            </p>
          </article>
          <article>
            <h3>Temporary deployment</h3>
            <p>
              The public demonstration is served through a temporary
              tunnel to a locally running application. Availability
              depends on the host computer and its backend, frontend
              and tunnel processes remaining active.
            </p>
          </article>
        </div>
        <p class="small-note">
          The assistant chat is held in page memory and is not saved as
          a persistent conversation by this frontend page. This does not
          mean that data sent to the external Gemini API is never
          processed or retained by that provider. Review Google's API
          terms and data-use settings before submitting any information.
        </p>
      </section>

      <section id="limitations" class="doc-section">
        <span class="eyebrow">10 · Limitations</span>
        <h2>What OneHealthNet does not claim</h2>
        <ul>
          <li>It is not a clinically validated diagnostic system.</li>
          <li>Performance on US NHANES data does not establish validity in Bangladesh.</li>
          <li>The NHANES 2021–2023 cohort was consulted during development and is not an untouched independent confirmation set.</li>
          <li>Exact training-cohort provenance for the deployed checkpoints still needs reconciliation with the latest experiment manifests.</li>
          <li>The CKD target does not establish chronicity from a single eGFR measurement.</li>
          <li>The liver target is an enzyme-and-BMI risk proxy, not confirmed NAFLD.</li>
          <li>The CVD target is based on self-reported conditions, not prospective events.</li>
          <li>Retrospective evaluation does not demonstrate future disease prediction.</li>
          <li>Displayed sensitivity signals are not causal explanations or SHAP values.</li>
          <li>The research assistant can make errors and is not a source of medical advice.</li>
        </ul>
      </section>

      <footer class="docs-footer">
        <h2>Explore OneHealthNet</h2>
        <p>Explore the research, try the working demonstration with synthetic data, or ask about the project.</p>
        <div class="hero-actions">
          <router-link to="/assessment" class="btn btn-primary">Try the application</router-link>
          <router-link to="/research" class="btn btn-ghost">Explore research</router-link>
          <router-link to="/assistant" class="btn btn-ghost">Ask the research assistant</router-link>
        </div>
        <p class="small-note">
          OneHealthNet is a research-stage health-risk screening project.
          It is not a substitute for professional medical advice.
        </p>
      </footer>
    </div>
  </div>
</template>

<script setup>
const diseases = [
  "Type 2 Diabetes",
  "Hypertension",
  "Chronic Kidney Disease",
  "Dyslipidemia",
  "Cardiovascular Disease",
  "Metabolic Syndrome",
  "Liver Disease Risk Proxy",
];

const stages = [
  {
    title: "Health assessment",
    description: "The Vue 3 frontend collects routine health information and optional laboratory report uploads.",
  },
  {
    title: "FastAPI and crosswalk",
    description: "The backend maps friendly form values into the canonical 104-feature NHANES input vector.",
  },
  {
    title: "Disease-specific preprocessing",
    description: "Four seeds use their respective median imputers and standard scalers.",
  },
  {
    title: "OneHealth-Net v3",
    description: "Each model applies disease-specific masking and produces seven probability outputs.",
  },
  {
    title: "Four-seed aggregation",
    description: "The four probability vectors are averaged for the final seven outputs.",
  },
  {
    title: "Risk presentation",
    description: "The frontend displays seven scores, risk categories and model-sensitivity indicators.",
  },
];

const metrics = [
  { name: "Diabetes", auroc: "0.8691", auprc: "0.6361" },
  { name: "Hypertension", auroc: "0.7986", auprc: "0.8202" },
  { name: "Chronic Kidney Disease", auroc: "0.8832", auprc: "0.5880" },
  { name: "Dyslipidemia", auroc: "0.7113", auprc: "0.7669" },
  { name: "Cardiovascular Disease", auroc: "0.8473", auprc: "0.4469" },
  { name: "Metabolic Syndrome", auroc: "0.8507", auprc: "0.7006" },
  { name: "Liver Disease Risk Proxy", auroc: "0.8252", auprc: "0.4492" },
];
</script>

<style scoped>
.docs-page {
  padding-bottom: 70px;
}

.docs-hero {
  padding: 45px 0 38px;
  max-width: 800px;
}

.docs-hero h1 {
  font-size: clamp(2.4rem, 6vw, 4.2rem);
  line-height: 1.08;
  margin: 18px 0;
}

.docs-hero h1 span {
  color: var(--teal-soft);
}

.docs-hero > p {
  max-width: 650px;
  font-size: 1.05rem;
}

.hero-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 24px;
}

.notice,
.contents,
.doc-section,
.docs-footer {
  border: 1px solid var(--border-glass);
  border-radius: 18px;
  padding: 26px;
  background: rgba(255, 255, 255, 0.025);
  margin-bottom: 24px;
}

.notice {
  border-left: 4px solid var(--teal);
}

.notice p,
.doc-section > p {
  margin-top: 10px;
  color: var(--text-secondary);
  line-height: 1.75;
}

.stats {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 14px;
  margin: 24px 0;
}

.stats article {
  padding: 22px;
  border: 1px solid var(--border-glass);
  border-radius: 15px;
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.stats strong {
  font-size: 2rem;
  color: var(--teal-soft);
}

.stats span {
  color: var(--text-secondary);
  font-size: 0.85rem;
}

.contents > div {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 15px;
}

.contents a {
  color: var(--teal-soft);
  text-decoration: none;
  font-size: 0.88rem;
}

.contents a:hover {
  text-decoration: underline;
}

.doc-section {
  scroll-margin-top: 100px;
}

.doc-section h2,
.docs-footer h2 {
  font-size: 1.65rem;
  margin-top: 10px;
}

.disease-grid,
.technical-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 14px;
  margin-top: 22px;
}

.disease-grid article,
.technical-grid article,
.architecture article {
  padding: 20px;
  border: 1px solid var(--border-glass);
  border-radius: 13px;
  background: rgba(255, 255, 255, 0.02);
}

.technical-grid h3,
.architecture h3 {
  font-size: 1rem;
  margin-bottom: 8px;
}

.technical-grid p,
.architecture p {
  font-size: 0.88rem;
  color: var(--text-secondary);
  line-height: 1.65;
}

.architecture {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 14px;
  margin-top: 22px;
}

.architecture article > span {
  font-size: 0.72rem;
  color: var(--teal-soft);
  letter-spacing: 0.08em;
}

.small-note {
  color: var(--text-muted);
  font-size: 0.82rem;
  line-height: 1.7;
  margin-top: 18px;
}

.metrics-wrap {
  overflow-x: auto;
  margin-top: 20px;
}

.metrics-wrap table {
  width: 100%;
  border-collapse: collapse;
  min-width: 420px;
}

.metrics-wrap th,
.metrics-wrap td {
  text-align: left;
  padding: 14px;
  border-bottom: 1px solid var(--border-glass);
  font-size: 0.87rem;
}

.metrics-wrap th {
  color: var(--teal-soft);
}

.endpoint-list {
  display: grid;
  gap: 9px;
  margin-top: 20px;
}

.endpoint-list article {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 10px;
  padding: 13px;
  border: 1px solid var(--border-glass);
  border-radius: 10px;
}

.endpoint-list code {
  color: var(--teal-soft);
}

.endpoint-list span {
  color: var(--text-secondary);
  font-size: 0.85rem;
}

.section-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 20px;
}

.doc-section ul {
  margin-top: 14px;
  padding-left: 22px;
}

.doc-section li {
  padding: 8px 0;
  color: var(--text-secondary);
  line-height: 1.6;
}

.docs-footer {
  text-align: center;
  padding: 38px 25px;
}

.docs-footer .hero-actions {
  justify-content: center;
}

@media (max-width: 650px) {
  .stats {
    grid-template-columns: repeat(2, 1fr);
  }

  .disease-grid,
  .technical-grid,
  .architecture {
    grid-template-columns: 1fr;
  }

  .notice,
  .contents,
  .doc-section {
    padding: 19px;
  }
}
</style>
