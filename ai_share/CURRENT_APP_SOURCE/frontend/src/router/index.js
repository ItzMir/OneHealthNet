import { createRouter, createWebHistory } from "vue-router";
import { useAuthStore } from "../store/auth";

const routes = [
  { path: "/", name: "home", component: () => import("../views/LandingPage.vue"), meta: { public: true, title: "OneHealthNet — Health Screening & Patient Preparation", description: "Organise health information, understand screening context and prepare for conversations with healthcare professionals." } },
  { path: "/how-it-works", name: "how-it-works", component: () => import("../views/HowItWorksPage.vue"), meta: { public: true, title: "How OneHealthNet Works", description: "Learn how OneHealthNet organises health information and presents research-stage screening estimates." } },
  { path: "/login", name: "login", component: () => import("../views/LoginPage.vue"), meta: { guestOnly: true, title: "Sign in | OneHealthNet" } },
  { path: "/register", name: "register", component: () => import("../views/RegisterPage.vue"), meta: { guestOnly: true, title: "Create an account | OneHealthNet" } },
  { path: "/verify-email", name: "verify-email", component: () => import("../views/VerifyEmailPage.vue"), meta: { guestOnly: true, title: "Verify email | OneHealthNet" } },
  { path: "/forgot-password", name: "forgot-password", component: () => import("../views/ForgotPasswordPage.vue"), meta: { guestOnly: true, title: "Reset password | OneHealthNet" } },
  { path: "/reset-password", name: "reset-password", component: () => import("../views/ResetPasswordPage.vue"), meta: { guestOnly: true, title: "Choose a new password | OneHealthNet" } },
  { path: "/profile", name: "profile", component: () => import("../views/ProfilePage.vue"), meta: { requiresAuth: true, title: "Your profile | OneHealthNet" } },
  { path: "/settings", name: "settings", component: () => import("../views/SettingsPage.vue"), meta: { requiresAuth: true, title: "Account settings | OneHealthNet" } },
  { path: "/assessment", name: "assessment", component: () => import("../views/AssessmentPage.vue"), meta: { requiresAuth: true, title: "Health assessment | OneHealthNet" } },
  { path: "/results", name: "results", component: () => import("../views/ResultsPage.vue"), meta: { requiresAuth: true, title: "Your screening results | OneHealthNet" } },
  { path: "/disease/:id", name: "disease-detail", component: () => import("../views/DiseaseDetailPage.vue"), props: true, meta: { requiresAuth: true, title: "Screening information | OneHealthNet" } },
  { path: "/progress", name: "progress", component: () => import("../views/ProgressPage.vue"), meta: { requiresAuth: true, title: "Your progress | OneHealthNet" } },
  { path: "/recommendations", name: "recommendations", component: () => import("../views/RecommendationsPage.vue"), meta: { requiresAuth: true, title: "Appointment preparation | OneHealthNet" } },
  { path: "/research", redirect: "/how-it-works" },
  { path: "/assistant", redirect: "/how-it-works" },
  { path: "/docs", redirect: "/how-it-works" },
  { path: "/vision", redirect: "/how-it-works" },
  { path: "/:pathMatch(.*)*", redirect: "/" },
];

const router = createRouter({ history: createWebHistory(), routes, scrollBehavior() { return { top: 0 }; } });
const PUBLIC_BASE_URL = String(import.meta.env.VITE_PUBLIC_BASE_URL || "").replace(/\/+$/, "");

function upsertMeta(selector, attribute, key, content) {
  let element = document.head.querySelector(selector);
  if (!element) {
    element = document.createElement("meta");
    element.setAttribute(attribute, key);
    document.head.appendChild(element);
  }
  element.setAttribute("content", content);
}

router.afterEach((to) => {
  if (typeof document === "undefined") return;
  const isPublic = to.meta?.public === true;
  const title = to.meta?.title || "OneHealthNet";
  const description = to.meta?.description || "OneHealthNet helps organise health information and prepare for healthcare conversations.";
  document.title = title;
  upsertMeta('meta[name="description"]', "name", "description", description);
  upsertMeta('meta[name="robots"]', "name", "robots", isPublic ? "index,follow" : "noindex,nofollow");
  upsertMeta('meta[property="og:site_name"]', "property", "og:site_name", "OneHealthNet");
  upsertMeta('meta[property="og:type"]', "property", "og:type", "website");
  upsertMeta('meta[property="og:title"]', "property", "og:title", title);
  upsertMeta('meta[property="og:description"]', "property", "og:description", description);
  upsertMeta('meta[name="twitter:card"]', "name", "twitter:card", "summary");
  upsertMeta('meta[name="twitter:title"]', "name", "twitter:title", title);
  upsertMeta('meta[name="twitter:description"]', "name", "twitter:description", description);

  let canonical = document.head.querySelector('link[rel="canonical"]');
  if (isPublic && PUBLIC_BASE_URL) {
    const canonicalUrl = new URL(to.path, `${PUBLIC_BASE_URL}/`).toString();
    if (!canonical) { canonical = document.createElement("link"); canonical.rel = "canonical"; document.head.appendChild(canonical); }
    canonical.href = canonicalUrl;
    upsertMeta('meta[property="og:url"]', "property", "og:url", canonicalUrl);
  } else {
    canonical?.remove();
    document.head.querySelector('meta[property="og:url"]')?.remove();
  }
});

router.beforeEach(async (to) => {
  const auth = useAuthStore();
  await auth.bootstrap();
  if (to.meta.requiresAuth && !auth.isAuthenticated) return { name: "login", query: { redirect: to.fullPath } };
  if (to.meta.guestOnly && auth.isAuthenticated) return { name: "profile" };
  return true;
});

export default router;
