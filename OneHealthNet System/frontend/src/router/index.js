import { createRouter, createWebHistory } from "vue-router";
import { useAuthStore } from "../store/auth";

const routes = [
  { path: "/", name: "home", component: () => import("../views/LandingPage.vue") },
  { path: "/how-it-works", name: "how-it-works", component: () => import("../views/HowItWorksPage.vue") },
  { path: "/login", name: "login", component: () => import("../views/LoginPage.vue"), meta: { guestOnly: true } },
  { path: "/register", name: "register", component: () => import("../views/RegisterPage.vue"), meta: { guestOnly: true } },
  { path: "/verify-email", name: "verify-email", component: () => import("../views/VerifyEmailPage.vue"), meta: { guestOnly: true } },
  { path: "/forgot-password", name: "forgot-password", component: () => import("../views/ForgotPasswordPage.vue"), meta: { guestOnly: true } },
  { path: "/reset-password", name: "reset-password", component: () => import("../views/ResetPasswordPage.vue"), meta: { guestOnly: true } },
  { path: "/profile", name: "profile", component: () => import("../views/ProfilePage.vue"), meta: { requiresAuth: true } },
  { path: "/settings", name: "settings", component: () => import("../views/SettingsPage.vue"), meta: { requiresAuth: true } },

  // Keep the original patient journey available, but protect all personal screening pages.
  // Assessment and history are not yet stored in the server database; see the page notices.
  { path: "/assessment", name: "assessment", component: () => import("../views/AssessmentPage.vue"), meta: { requiresAuth: true } },
  { path: "/results", name: "results", component: () => import("../views/ResultsPage.vue"), meta: { requiresAuth: true } },
  { path: "/disease/:id", name: "disease-detail", component: () => import("../views/DiseaseDetailPage.vue"), props: true, meta: { requiresAuth: true } },
  { path: "/progress", name: "progress", component: () => import("../views/ProgressPage.vue"), meta: { requiresAuth: true } },
  { path: "/recommendations", name: "recommendations", component: () => import("../views/RecommendationsPage.vue"), meta: { requiresAuth: true } },

  // Retire only the old research/technical pages. Patient-facing routes above stay intact.
  { path: "/research", redirect: "/how-it-works" },
  { path: "/assistant", redirect: "/how-it-works" },
  { path: "/docs", redirect: "/how-it-works" },
  { path: "/vision", redirect: "/how-it-works" },
  { path: "/:pathMatch(.*)*", redirect: "/" },
];

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior() { return { top: 0 }; },
});

router.beforeEach(async (to) => {
  const auth = useAuthStore();
  await auth.bootstrap();
  if (to.meta.requiresAuth && !auth.isAuthenticated) {
    return { name: "login", query: { redirect: to.fullPath } };
  }
  if (to.meta.guestOnly && auth.isAuthenticated) return { name: "profile" };
  return true;
});

export default router;
