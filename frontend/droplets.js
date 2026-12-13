(function () {
  const canvas = document.getElementById("droplets");
  if (!canvas) {
    return;
  }
  const ctx = canvas.getContext("2d");
  const STORAGE_KEY = "yupilot.droplets";
  const MAX_DROPS = 11;
  const FRAME_MS = 33;

  let width = 0;
  let height = 0;
  let drops = [];
  let splashes = [];
  let running = false;
  let rafId = null;
  let lastFrame = 0;
  let nextSpawn = 0;

  function enabled() {
    return localStorage.getItem(STORAGE_KEY) !== "off";
  }

  function reduceMotion() {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    width = window.innerWidth;
    height = window.innerHeight;
    canvas.width = Math.floor(width * dpr);
    canvas.height = Math.floor(height * dpr);
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function spawn() {
    const fall = height * (0.3 + Math.random() * 0.45);
    const duration = 3.2 + Math.random() * 3.4;
    drops.push({
      x: Math.random() * width,
      y: -10,
      vx: (Math.random() - 0.5) * 10,
      vy: fall / duration,
      target: -10 + fall,
      radius: 0.9 + Math.random() * 1.5,
    });
  }

  function land(drop) {
    splashes.push({ x: drop.x, y: drop.target, life: 0.36, max: 0.36 });
  }

  function drawDrops() {
    for (let index = drops.length - 1; index >= 0; index -= 1) {
      const drop = drops[index];
      drop.x += drop.vx;
      drop.y += drop.vy;
      if (drop.y >= drop.target) {
        land(drop);
        drops.splice(index, 1);
        continue;
      }

      const length = Math.min(26, drop.vy * 6);
      const tailX = drop.x - drop.vx * (length / drop.vy);
      const tailY = drop.y - length;
      const gradient = ctx.createLinearGradient(tailX, tailY, drop.x, drop.y);
      gradient.addColorStop(0, "rgba(90,150,190,0)");
      gradient.addColorStop(0.7, "rgba(90,150,190,0.22)");
      gradient.addColorStop(1, "rgba(70,130,172,0.55)");

      ctx.strokeStyle = gradient;
      ctx.lineWidth = drop.radius;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(tailX, tailY);
      ctx.lineTo(drop.x, drop.y);
      ctx.stroke();
    }
  }

  function drawSplashes(dt) {
    for (let index = splashes.length - 1; index >= 0; index -= 1) {
      const splash = splashes[index];
      splash.life -= dt;
      if (splash.life <= 0) {
        splashes.splice(index, 1);
        continue;
      }
      const alpha = splash.life / splash.max;
      ctx.strokeStyle = `rgba(226,247,255,${(0.35 * alpha).toFixed(3)})`;
      ctx.lineWidth = 0.9;
      ctx.beginPath();
      ctx.arc(splash.x, splash.y, 1.4 + (1 - alpha) * 6, 0, Math.PI * 2);
      ctx.stroke();
    }
  }

  function frame(now) {
    if (!running) {
      return;
    }
    rafId = window.requestAnimationFrame(frame);
    if (now - lastFrame < FRAME_MS) {
      return;
    }
    const dt = Math.min((now - lastFrame) / 1000, 0.08);
    lastFrame = now;

    if (now > nextSpawn) {
      if (drops.length < MAX_DROPS) {
        spawn();
      }
      nextSpawn = now + 900 + Math.random() * 1400;
    }

    ctx.clearRect(0, 0, width, height);
    drawDrops();
    drawSplashes(dt);
  }

  function start() {
    if (running || !enabled() || reduceMotion()) {
      return;
    }
    resize();
    running = true;
    lastFrame = 0;
    nextSpawn = 0;
    rafId = window.requestAnimationFrame(frame);
  }

  function stop() {
    running = false;
    if (rafId) {
      window.cancelAnimationFrame(rafId);
      rafId = null;
    }
    drops = [];
    splashes = [];
    ctx.clearRect(0, 0, width, height);
  }

  function refresh() {
    if (enabled() && !reduceMotion()) {
      start();
    } else {
      stop();
    }
  }

  window.addEventListener("resize", () => {
    if (running) {
      resize();
    }
  });

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      stop();
    } else {
      refresh();
    }
  });

  window.droplets = {
    refresh,
    setEnabled(value) {
      localStorage.setItem(STORAGE_KEY, value ? "on" : "off");
      refresh();
    },
    isEnabled: enabled,
  };

  refresh();
})();
