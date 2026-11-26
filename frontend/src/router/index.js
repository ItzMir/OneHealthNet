
import { createRouter, createWebHistory } from "vue-router";

const routes = [
  {
    path: "/",
    name: "landing",
    component: () => import("../views/LandingPage.vue"),
  },
  {
    path: "/assessment",
    name: "assessment",
    component: () => import("../views/AssessmentPage.vue"),
  },
  {
    path: "/results",
    name: "results",
    component: () => import("../views/ResultsPage.vue"),
  },
  {
    path: "/disease/:id",
    name: "disease-detail",
    component: () => import("../views/DiseaseDetailPage.vue"),
    props: true,
  },
  {
    path: "/recommendations",
    name: "recommendations",
    component: () => import("../views/RecommendationsPage.vue"),
  },
  {
    path: "/research",
    name: "research",
    component: () => import("../views/ResearchPage.vue"),
  },
  {
    path: "/vision",
    name: "vision",
    component: () => import("../views/VisionPage.vue"),
  },
  {
    path: "/progress",
    name: "progress",
    component: () => import("../views/ProgressPage.vue"),
  },
  {
    path: "/docs",
    name: "docs",
    component: () => import("../views/DocsPage.vue"),
  },
  {
    path: "/assistant",
    name: "research-assistant",
    component: () => import("../views/ResearchAssistantPage.vue"),
  },
];

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior() {
    return { top: 0 };
  },
});

export default router;
