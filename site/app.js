// reelforge landing: stamps, carbon copies, reel-to-ledger sync, copy buttons.
(() => {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Stamps press in, station by station, once the ticket is on screen.
  const ticket = document.querySelector(".ticket");
  if (ticket && !reduced && "IntersectionObserver" in window) {
    ticket.querySelectorAll(".stations li").forEach((li, i) => li.querySelector(".stamp").style.setProperty("--i", i));
    ticket.classList.add("armed");
    const io = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) {
        ticket.classList.add("stamping");
        io.disconnect();
      }
    }, { threshold: 0.35 });
    io.observe(ticket);
  }

  // Carbon copies: the selected tab brings its sheet to the front.
  const copies = document.querySelector("[data-copies]");
  if (copies) {
    const tabs = [...copies.querySelectorAll('[role="tab"]')];
    const order = ["reel", "facts"];
    const sheetOf = (name) => copies.querySelector(`#copy-${name}`);
    const select = (name, focus) => {
      const rest = order.filter((n) => n !== name);
      [name, ...rest].forEach((n, pos) => {
        const sheet = sheetOf(n);
        sheet.dataset.pos = String(pos);
        sheet.inert = pos !== 0;
        sheet.setAttribute("aria-hidden", pos !== 0 ? "true" : "false");
      });
      tabs.forEach((t) => {
        const on = t.dataset.sheet === name;
        t.setAttribute("aria-selected", String(on));
        t.tabIndex = on ? 0 : -1;
        if (on && focus) t.focus();
      });
      const video = sheetOf("reel").querySelector("video");
      if (name === "reel" && !reduced) video.play().catch(() => {});
      else video.pause();
    };
    tabs.forEach((t, i) => {
      t.addEventListener("click", () => select(t.dataset.sheet));
      t.addEventListener("keydown", (e) => {
        const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
        if (!step) return;
        e.preventDefault();
        select(tabs[(i + step + tabs.length) % tabs.length].dataset.sheet, true);
      });
    });
    select("reel");
    if (reduced) sheetOf("reel").querySelector("video").removeAttribute("autoplay");

  }

  // The reel's timecode lights the ledger line of each scene.
  const video = document.getElementById("sync-video");
  const rows = [...document.querySelectorAll(".ledger > li")];
  const play = document.querySelector("[data-play]");
  const tc = document.querySelector("[data-timecode]");
  if (video && rows.length) {
    const fmt = (t) => `${Math.floor(t / 60)}:${(t % 60).toFixed(1).padStart(4, "0")}`;
    let current = null;
    const light = (t) => {
      const row = rows.find((r) => t >= +r.dataset.start && t < +r.dataset.end) || rows[rows.length - 1];
      if (row === current) return;
      if (current) current.removeAttribute("data-active");
      row.setAttribute("data-active", "");
      current = row;
      // Keep the lit line next to the reel: scroll the ledger, never the page.
      const box = row.parentElement;
      const top = row.offsetTop - box.offsetTop;
      if (top < box.scrollTop || top + row.offsetHeight > box.scrollTop + box.clientHeight) {
        box.scrollTo({ top: Math.max(0, top - 12), behavior: reduced ? "auto" : "smooth" });
      }
    };
    const tick = () => {
      tc.textContent = fmt(video.currentTime);
      light(video.currentTime);
      if (!video.paused) requestAnimationFrame(tick);
    };
    const setPlaying = (on) => {
      play.setAttribute("aria-pressed", String(on));
      play.querySelector("[data-label]").textContent = on ? "Pause" : "Play";
      play.querySelector("use").setAttribute("href", on ? "#i-pause" : "#i-play");
    };
    play.addEventListener("click", () => (video.paused ? video.play() : video.pause()));
    video.addEventListener("play", () => { setPlaying(true); requestAnimationFrame(tick); });
    video.addEventListener("pause", () => setPlaying(false));
    video.addEventListener("ended", () => setPlaying(false));
    video.addEventListener("seeked", tick);
    rows.forEach((r) => r.querySelector("button").addEventListener("click", () => {
      video.currentTime = +r.dataset.start + 0.05;
      video.play().catch(() => {});
    }));
    light(0);


    // Start the sync reel when it scrolls into view, once.
    if (!reduced && "IntersectionObserver" in window) {
      const io = new IntersectionObserver((entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          video.play().catch(() => {});
          io.disconnect();
        }
      }, { threshold: 0.6 });
      io.observe(video);
    }
  }

  // Mute / Unmute buttons, for the sync reel and the hero reel.
  document.querySelectorAll("[data-sound], [data-sound-for]").forEach((btn) => {
    const v = btn.dataset.soundFor
      ? document.querySelector(`#${btn.dataset.soundFor} video`)
      : document.getElementById("sync-video");
    if (!v) return;
    btn.addEventListener("click", () => {
      v.muted = !v.muted;
      if (!v.muted && v.paused) v.play().catch(() => {});
      btn.setAttribute("aria-pressed", String(!v.muted));
      btn.textContent = v.muted ? "Unmute" : "Mute";
    });
  });

  // Production reels load and play only while visible.
  const lazy = [...document.querySelectorAll("video[data-lazy-src]")];
  if (lazy.length && "IntersectionObserver" in window) {
    const io = new IntersectionObserver((entries) => {
      entries.forEach(({ target, isIntersecting }) => {
        if (isIntersecting) {
          if (!target.src) target.src = target.dataset.lazySrc;
          if (!reduced) target.play().catch(() => {});
        } else {
          target.pause();
        }
      });
    }, { rootMargin: "120px" });
    lazy.forEach((v) => io.observe(v));
  } else {
    lazy.forEach((v) => { v.src = v.dataset.lazySrc; v.controls = true; });
  }

  // Copy buttons: say what happened, and how to recover when the clipboard refuses.
  document.querySelectorAll("[data-copy]").forEach((btn) => {
    const label = btn.querySelector("[data-label]");
    const idle = label.textContent;
    btn.addEventListener("click", async () => {
      const text = document.getElementById(btn.dataset.copy).textContent.trim();
      try {
        await navigator.clipboard.writeText(text);
        btn.dataset.state = "done";
        label.textContent = "Copied";
      } catch {
        btn.dataset.state = "fail";
        label.textContent = "Select and copy";
        const range = document.createRange();
        range.selectNodeContents(document.getElementById(btn.dataset.copy));
        const sel = getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
      }
      clearTimeout(btn._t);
      btn._t = setTimeout(() => { delete btn.dataset.state; label.textContent = idle; }, 2200);
    });
  });
})();
