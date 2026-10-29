<template>
  <div ref="el" class="tilt-wrap" @mousemove="onMove" @mouseleave="onLeave">
    <slot />
  </div>
</template>

<script setup>
import { ref } from "vue";

const props = defineProps({
  max: { type: Number, default: 8 }, // max rotation in degrees
});

const el = ref(null);

function onMove(e) {
  const rect = el.value.getBoundingClientRect();
  const px = (e.clientX - rect.left) / rect.width - 0.5;
  const py = (e.clientY - rect.top) / rect.height - 0.5;
  const rotateY = px * props.max * 2;
  const rotateX = -py * props.max * 2;
  const child = el.value.firstElementChild;
  if (child) {
    child.style.transform = `perspective(900px) rotateX(${rotateX}deg) rotateY(${rotateY}deg) translateY(-4px)`;
  }
}

function onLeave() {
  const child = el.value.firstElementChild;
  if (child) {
    child.style.transform = "perspective(900px) rotateX(0deg) rotateY(0deg) translateY(0)";
  }
}
</script>

<style scoped>
.tilt-wrap {
  height: 100%;
}

.tilt-wrap > :deep(*) {
  transform-style: preserve-3d;
  transition: transform 0.35s cubic-bezier(0.22, 1, 0.36, 1);
  height: 100%;
}
</style>
