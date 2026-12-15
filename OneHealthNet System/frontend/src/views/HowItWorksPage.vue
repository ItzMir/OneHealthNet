<template>
  <section class="section page"><div class="container content">
    <header class="hero"><span class="eyebrow">HOW ONEHEALTHNET WORKS</span><h1>Make your health information<br><span class="gradient-text-animated">easier to understand and discuss.</span></h1><p>OneHealthNet is being developed as a Bangladesh-first, AI-assisted chronic-disease screening and patient-preparation service. It helps organise health information and prepare a clearer conversation with a healthcare professional.</p></header>
    <div class="steps">
      <article class="glass-panel step"><span>01</span><div><h2>Share your health information</h2><p>Enter relevant background, symptoms, measurements and available laboratory results. Documents can help reduce manual entry, but extracted values must always be checked.</p></div></article>
      <article class="glass-panel step"><span>02</span><div><h2>Review the screening summary</h2><p>The screening model can produce estimates for seven chronic-disease targets. The current model is research-stage and has not been validated for clinical use in Bangladesh.</p></div></article>
      <article class="glass-panel step"><span>03</span><div><h2>Prepare for a clinician conversation</h2><p>The planned patient brief will organise important information, identify gaps and help patients prepare questions. Any suggested test or follow-up will be governed by reviewed clinical rules.</p></div></article>
      <article class="glass-panel step"><span>04</span><div><h2>Keep the clinician in the decision loop</h2><p>A qualified healthcare professional remains responsible for diagnosis, further investigation and treatment decisions. OneHealthNet does not prescribe or replace professional care.</p></div></article>
    </div>
    <div class="notice"><strong>Important</strong><p>OneHealthNet is not an emergency service. Do not delay urgent medical care because of an online screening result. The current application is undergoing product and clinical-readiness development.</p></div>
    <div class="actions"><router-link to="/register" class="btn btn-primary">Create your account</router-link><router-link to="/login" class="btn btn-ghost">Sign in</router-link></div>
  </div></section>
</template>
<style scoped>
.page{padding-top:78px}.content{max-width:1020px}.hero{max-width:800px;margin-bottom:38px}.hero h1{font-size:clamp(2.2rem,5vw,3.6rem);line-height:1.1;margin:15px 0}.hero p{font-size:1rem;line-height:1.75}.steps{display:grid;grid-template-columns:1fr 1fr;gap:16px}.step{padding:24px;display:flex;gap:17px;align-items:flex-start}.step>span{font:700 1.1rem var(--font-mono);color:var(--teal-soft)}.step h2{font-size:1.05rem;margin-bottom:9px}.step p{font-size:.87rem;line-height:1.7}.notice{margin-top:24px;padding:18px 20px;border:1px solid var(--border-glass-strong);border-radius:var(--radius-md);background:rgba(251,191,36,.05)}.notice strong{color:#fcd34d;font-size:.85rem}.notice p{font-size:.83rem;margin-top:6px}.actions{display:flex;gap:12px;flex-wrap:wrap;margin-top:26px}@media(max-width:700px){.steps{grid-template-columns:1fr}.hero h1{font-size:2.4rem}}
</style>
