<template>
  <section class="progress-page section">
    <div class="container">
      <header class="section-head">
        <span class="eyebrow">Your progress</span>
        <h1>Your health <span class="gradient-text-animated">roadmaps</span></h1>
        <p class="section-sub">Keep a separate preparation checklist for each screening area. These are personal organisation prompts, not a clinical care plan or instructions to obtain treatment.</p>
      </header>

      <section class="roadmap-tools glass-panel" aria-labelledby="add-roadmap-heading">
        <div>
          <h2 id="add-roadmap-heading">Add a disease roadmap</h2>
          <p>Each roadmap has its own tasks and progress. Changes are saved in this browser for your account.</p>
        </div>
        <form class="add-roadmap-form" @submit.prevent="addRoadmap">
          <label class="sr-only" for="roadmap-disease">Choose a screening area</label>
          <select id="roadmap-disease" v-model="selectedDisease">
            <option value="">Choose a screening area</option>
            <option v-for="diseaseId in progressStore.availableRoadmapIds" :key="diseaseId" :value="diseaseId">
              {{ diseaseNames[diseaseId] || diseaseId }}
            </option>
          </select>
          <button class="btn btn-primary" type="submit" :disabled="!selectedDisease">Add roadmap</button>
        </form>
      </section>

      <div v-if="!progressStore.roadmaps.length" class="empty-state glass-panel">
        <h2>No roadmaps yet</h2>
        <p>Add a screening area above to create its independent checklist.</p>
      </div>

      <div v-else class="roadmap-grid">
        <article v-for="roadmap in progressStore.roadmaps" :key="roadmap.diseaseId" class="roadmap-card glass-panel">
          <header class="roadmap-header">
            <div>
              <span class="eyebrow">Personal roadmap</span>
              <h2>{{ roadmap.title }}</h2>
              <p>{{ roadmap.completedCount }} of {{ roadmap.items.length }} tasks completed · {{ roadmap.remainingCount }} remaining</p>
            </div>
            <button class="remove-roadmap" type="button" @click="removeRoadmap(roadmap.diseaseId)">Remove</button>
          </header>

          <div class="progress-track" role="progressbar" :aria-label="`${roadmap.title} progress`"
            :aria-valuenow="roadmap.completionPct" aria-valuemin="0" aria-valuemax="100">
            <div class="progress-fill" :style="{ width: `${roadmap.completionPct}%` }"></div>
          </div>
          <div class="roadmap-progress">
            <strong>{{ roadmap.completionPct }}%</strong>
            <span v-if="roadmap.isComplete" class="complete-label">Roadmap complete</span>
            <span v-else>Progress for this roadmap only</span>
          </div>

          <section v-for="category in categories" :key="category.key" class="task-group">
            <h3>{{ category.label }}</h3>
            <p v-if="!itemsFor(roadmap, category.key).length" class="no-tasks">No tasks in this section yet.</p>
            <div v-for="item in itemsFor(roadmap, category.key)" :key="item.id" class="task-row" :class="{ done: item.done }">
              <label class="task-label">
                <input type="checkbox" :checked="item.done" :aria-label="`${item.done ? 'Reopen' : 'Complete'}: ${item.text}`"
                  @change="progressStore.toggleAction(item.id)" />
                <span>{{ item.text }}</span>
              </label>
              <button class="remove-task" type="button" :aria-label="`Remove task: ${item.text}`"
                @click="progressStore.removeAction(item.id)">Remove</button>
            </div>
          </section>

          <form class="add-task-form" @submit.prevent="addTask(roadmap.diseaseId)">
            <label :for="`new-task-${roadmap.diseaseId}`">Add your own preparation task</label>
            <div class="add-task-row">
              <input :id="`new-task-${roadmap.diseaseId}`" v-model="taskDrafts[roadmap.diseaseId]" maxlength="240"
                placeholder="e.g. Organise reports from my last appointment" />
              <button class="btn btn-ghost" type="submit" :disabled="!taskDrafts[roadmap.diseaseId]?.trim()">Add task</button>
            </div>
          </form>
        </article>
      </div>

      <section class="history-section">
        <header class="history-heading">
          <div><span class="eyebrow">Screening history</span><h2>Saved assessment snapshots</h2></div>
          <span v-if="progressStore.hasHistory" class="history-count">{{ progressStore.assessmentHistory.length }} saved</span>
        </header>
        <div v-if="progressStore.historyLoading" class="empty-state glass-panel">Loading saved assessment history…</div>
        <p v-else-if="progressStore.historyError" class="error-note" role="alert">{{ progressStore.historyError }}</p>
        <div v-else-if="!progressStore.hasHistory" class="empty-state glass-panel">
          <h3>No saved assessments yet</h3>
          <p>Complete an assessment and accept the consent notice to save your screening history.</p>
          <router-link to="/assessment" class="btn btn-primary">Start assessment</router-link>
        </div>
        <template v-else>
          <div class="trend-grid">
            <article v-for="result in latestResults" :key="result.disease" class="trend-card glass-panel">
              <div class="trend-top"><span class="trend-name">{{ result.name }}</span><TrendArrow :trend="progressStore.trendFor(result.disease)" /></div>
              <div class="trend-value" :class="levelClass(result.level)">{{ result.risk !== null ? `${Math.round(result.risk * 100)}%` : "—" }}</div>
              <span class="trend-level">{{ result.level }}</span>
            </article>
          </div>
          <section class="history-panel glass-panel">
            <ul class="history-list">
              <li v-for="entry in progressStore.assessmentHistory" :key="entry.id">
                <span class="history-date">{{ formatDate(entry.timestamp) }}</span>
                <span class="history-summary">{{ summarize(entry.results) }}</span>
                <router-link :to="{ name: 'results', query: { assessment: entry.id } }">Open this assessment</router-link>
              </li>
            </ul>
          </section>
        </template>
      </section>

      <section class="awareness-panel glass-panel">
        <h2>Important limitations</h2>
        <ul><li v-for="note in awarenessNotes" :key="note">{{ note }}</li></ul>
        <p class="storage-note">Roadmaps are stored in this browser's local storage, partitioned by account ID. They are not encrypted, server-synced, or suitable for shared/public devices.</p>
      </section>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { useAuthStore } from "../store/auth";
import { useProgressStore } from "../store/progress";
import TrendArrow from "../components/TrendArrow.vue";
import { AWARENESS_NOTES } from "../assets/nextSteps";
import { DISEASE_DISPLAY_NAMES } from "../assets/diseaseNames";

const auth = useAuthStore();
const progressStore = useProgressStore();
const selectedDisease = ref("");
const taskDrafts = reactive({});
const categories = [
  { key: "prepare", label: "Information and records to organise" },
  { key: "questions", label: "Questions to discuss with a clinician" },
];
const diseaseNames = DISEASE_DISPLAY_NAMES;
const awarenessNotes = AWARENESS_NOTES;
const latestResults = computed(() => progressStore.latestAssessment?.results || []);

onMounted(() => progressStore.loadServerHistory(auth.user?.id));

function itemsFor(roadmap, category) { return roadmap.items.filter((item) => item.category === category); }
function addRoadmap() {
  if (!selectedDisease.value) return;
  progressStore.addRoadmap(selectedDisease.value, true);
  selectedDisease.value = "";
}
function addTask(diseaseId) {
  const text = String(taskDrafts[diseaseId] || "").trim();
  if (!text) return;
  progressStore.addTask(diseaseId, text, "prepare");
  taskDrafts[diseaseId] = "";
}
function removeRoadmap(diseaseId) {
  const title = diseaseNames[diseaseId] || diseaseId;
  if (window.confirm(`Remove the ${title} roadmap and its locally saved tasks?`)) progressStore.removeRoadmap(diseaseId);
}
function levelClass(level) { return `level-${(level || "").toLowerCase().replace(" ", "-")}`; }
function formatDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Unknown date" : date.toLocaleString();
}
function summarize(results = []) {
  const highest = [...results].filter((item) => typeof item.risk === "number").sort((a, b) => b.risk - a.risk)[0];
  return highest ? `Highest screening estimate: ${highest.name} (${Math.round(highest.risk * 100)}%)` : "No usable estimate returned";
}
</script>

<style scoped>
.section-head{max-width:760px;margin-bottom:26px}.section-head h1{font-size:clamp(2rem,4vw,2.6rem);margin:10px 0}.section-sub{line-height:1.7;color:var(--text-secondary)}
.roadmap-tools{padding:22px 24px;display:flex;justify-content:space-between;align-items:center;gap:20px;margin-bottom:20px}.roadmap-tools h2{font-size:1.05rem;margin-bottom:6px}.roadmap-tools p{font-size:.82rem;color:var(--text-secondary);line-height:1.5}.add-roadmap-form{display:flex;gap:10px;min-width:min(430px,50%)}.add-roadmap-form select{flex:1;min-width:0}
.roadmap-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.roadmap-card{padding:22px;min-width:0}.roadmap-header{display:flex;justify-content:space-between;gap:14px;align-items:flex-start}.roadmap-header h2{font-size:1.12rem;margin:5px 0}.roadmap-header p{font-size:.76rem;color:var(--text-muted)}
.remove-roadmap,.remove-task{border:0;background:none;color:var(--text-muted);font-size:.72rem;cursor:pointer}.remove-roadmap:hover,.remove-task:hover{color:var(--risk-moderate)}.progress-track{height:7px;border-radius:99px;background:rgba(148,178,220,.14);overflow:hidden;margin:18px 0 8px}.progress-fill{height:100%;background:linear-gradient(90deg,var(--teal),var(--blue),var(--violet));transition:width .25s ease}.roadmap-progress{display:flex;justify-content:space-between;gap:12px;font-size:.74rem;color:var(--text-muted)}.roadmap-progress strong{color:var(--teal-soft);font-family:var(--font-mono)}.complete-label{color:var(--teal-soft)}
.task-group{margin-top:20px}.task-group h3{font-size:.78rem;text-transform:uppercase;letter-spacing:.04em;color:var(--text-muted);margin-bottom:8px}.no-tasks{font-size:.78rem;color:var(--text-muted)}.task-row{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;padding:10px 0;border-bottom:1px solid var(--border-glass)}.task-label{display:flex;align-items:flex-start;gap:10px;font-size:.82rem;line-height:1.5;min-width:0}.task-label input{width:auto;accent-color:var(--teal);margin-top:3px;flex:0 0 auto}.task-row.done .task-label span{text-decoration:line-through;color:var(--text-muted)}.remove-task{flex:0 0 auto;margin-top:2px}
.add-task-form{margin-top:18px}.add-task-form label{display:block;font-size:.76rem;color:var(--text-secondary);margin-bottom:8px}.add-task-row{display:flex;gap:8px}.add-task-row input{min-width:0;flex:1}.empty-state{padding:28px;text-align:center;margin:16px 0}.empty-state h2,.empty-state h3{margin-bottom:8px}.empty-state p{font-size:.84rem;color:var(--text-secondary);margin-bottom:12px}
.history-section{margin-top:40px}.history-heading{display:flex;justify-content:space-between;align-items:flex-end;margin-bottom:14px}.history-heading h2{font-size:1.2rem;margin-top:5px}.history-count{font-size:.75rem;color:var(--text-muted)}.trend-grid{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:10px;margin-bottom:16px}.trend-card{padding:14px 12px;display:flex;flex-direction:column;gap:7px;min-width:0}.trend-top{display:flex;justify-content:space-between;align-items:center;gap:6px}.trend-name{font-size:.7rem;color:var(--text-muted);line-height:1.35}.trend-value{font:700 1.35rem var(--font-display)}.level-low{color:var(--risk-low)}.level-moderate{color:var(--risk-moderate)}.level-high{color:var(--risk-high)}.level-very-high{color:var(--risk-veryhigh)}.trend-level{font-size:.68rem;color:var(--text-muted)}
.history-panel,.awareness-panel{padding:20px 22px;margin-top:14px}.history-list{display:flex;flex-direction:column;gap:12px;padding:0;margin:0;list-style:none}.history-list li{display:flex;flex-direction:column;gap:5px;padding-bottom:12px;border-bottom:1px solid var(--border-glass)}.history-date{font:.7rem var(--font-mono);color:var(--text-muted)}.history-summary{font-size:.82rem}.history-list a{font-size:.76rem;color:var(--teal-soft)}.error-note{color:var(--risk-moderate);padding:12px}.awareness-panel{margin-top:22px}.awareness-panel h2{font-size:1rem;margin-bottom:10px}.awareness-panel ul{padding-left:18px;display:grid;gap:8px}.awareness-panel li{font-size:.78rem;line-height:1.55;color:var(--text-secondary)}.storage-note{font-size:.75rem;line-height:1.55;color:var(--text-muted);margin-top:12px}
.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
@media(max-width:1080px){.trend-grid{grid-template-columns:repeat(4,minmax(0,1fr))}}@media(max-width:850px){.roadmap-tools{align-items:stretch;flex-direction:column}.add-roadmap-form{min-width:0;width:100%}.roadmap-grid{grid-template-columns:1fr}}@media(max-width:620px){.trend-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.add-roadmap-form,.add-task-row{flex-direction:column}.roadmap-card{padding:18px}.roadmap-progress{font-size:.7rem}}
</style>
