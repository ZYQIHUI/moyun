<template>
  <div class="app-loading">
    <div class="load-seal">墨</div>
    <div class="load-title">墨韵 Coding Agent</div>
    <div class="load-dots">
      <span class="load-dot"></span>
      <span class="load-dot"></span>
      <span class="load-dot"></span>
    </div>
  </div>
</template>

<style scoped>
.app-loading {
  position: fixed;
  inset: 0;
  background: #1a1a1a;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 20px;
  z-index: 9999;
}

.load-seal {
  width: 64px;
  height: 64px;
  background: var(--seal-red, #b8352a);
  color: var(--paper-white, #f5f0e8);
  font-size: 28px;
  font-family: var(--font-serif, serif);
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  transform: rotate(-2deg);
  box-shadow: 2px 2px 8px rgba(0, 0, 0, 0.4);
  line-height: 1;
}

.load-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--paper-warm, #e8e0d0);
  font-family: var(--font-serif, serif);
  letter-spacing: 3px;
}

.load-dots {
  display: flex;
  gap: 8px;
}

.load-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--paper-warm, #e8e0d0);
  opacity: 0.3;
  animation: load-blink 1.4s ease-in-out infinite;
}

.load-dot:nth-child(2) { animation-delay: 0.2s; }
.load-dot:nth-child(3) { animation-delay: 0.4s; }

@keyframes load-blink {
  0%, 80%, 100% { opacity: 0.3; }
  40% { opacity: 1; }
}
</style>
