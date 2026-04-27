(() => {
  const root = document.documentElement;
  const themeToggle = document.getElementById("themeToggle");
  const timeToggle = document.getElementById("timeToggle");
  const liveTimePanel = document.getElementById("liveTimePanel");
  const localTheme = localStorage.getItem("ui-theme");
  if (localTheme) {
    root.setAttribute("data-theme", localTheme);
  }

  const syncThemeToggleLabel = () => {
    if (!themeToggle) return;
    const current = root.getAttribute("data-theme") || "dark";
    themeToggle.textContent = current === "dark" ? "Theme Dark" : "Theme Light";
    themeToggle.classList.toggle("toggle-on", current === "dark");
  };

  const colors = () => ({
    text: getComputedStyle(root).getPropertyValue("--text").trim() || "#e9f2ff",
    muted: getComputedStyle(root).getPropertyValue("--muted").trim() || "#8fa6c0",
    primary: getComputedStyle(root).getPropertyValue("--primary").trim() || "#22d3ee",
    danger: getComputedStyle(root).getPropertyValue("--danger").trim() || "#ff5f86",
    success: getComputedStyle(root).getPropertyValue("--success").trim() || "#2bd99f",
    warning: getComputedStyle(root).getPropertyValue("--warning").trim() || "#ffb02e",
    cardStroke: "rgba(130, 160, 200, 0.18)",
  });

  const csrfToken = (() => {
    const cookie = document.cookie
      .split(";")
      .map((v) => v.trim())
      .find((v) => v.startsWith("csrftoken="));
    return cookie ? cookie.split("=")[1] : "";
  })();

  if (themeToggle) {
    syncThemeToggleLabel();
    themeToggle.addEventListener("click", async () => {
      const current = root.getAttribute("data-theme");
      const next = current === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      localStorage.setItem("ui-theme", next);
      try {
        await fetch("/accounts/toggle-theme/", {
          method: "POST",
          headers: { "X-CSRFToken": csrfToken },
        });
      } catch (err) {
        console.debug("Theme sync failed", err);
      }
      syncThemeToggleLabel();
    });
  }

  if (liveTimePanel) {
    const stateKey = "show-live-time";
    let showLiveTime = localStorage.getItem(stateKey);
    showLiveTime = showLiveTime === null ? "true" : showLiveTime;

    const updateButton = () => {
      if (timeToggle) {
        const isOn = showLiveTime === "true";
        timeToggle.textContent = isOn ? "Clock ON" : "Clock OFF";
        timeToggle.classList.toggle("toggle-on", isOn);
      }
    };

    const drawLiveTime = () => {
      if (showLiveTime !== "true") {
        liveTimePanel.classList.add("hidden");
        return;
      }
      const now = new Date();
      const ist = new Intl.DateTimeFormat("en-IN", {
        timeZone: "Asia/Kolkata",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: true,
        day: "2-digit",
        month: "short",
        year: "numeric",
      }).format(now);
      liveTimePanel.textContent = `IST ${ist}`;
      liveTimePanel.classList.remove("hidden");
    };

    drawLiveTime();
    updateButton();
    setInterval(drawLiveTime, 1000);

    if (timeToggle) {
      timeToggle.addEventListener("click", () => {
        showLiveTime = showLiveTime === "true" ? "false" : "true";
        localStorage.setItem(stateKey, showLiveTime);
        updateButton();
        drawLiveTime();
      });
    }
  }

  const liveModeToggle = document.getElementById("liveModeToggle");
  if (liveModeToggle) {
    const key = "dashboard-live-mode";
    let liveMode = localStorage.getItem(key) === "true";
    let timerId = null;

    const refreshMs = 45000;
    const paint = () => {
      liveModeToggle.textContent = liveMode ? "Live Mode ON" : "Live Mode OFF";
      liveModeToggle.classList.toggle("toggle-on", liveMode);
    };

    const apply = () => {
      if (timerId) {
        clearInterval(timerId);
        timerId = null;
      }
      if (liveMode) {
        timerId = setInterval(() => {
          window.location.reload();
        }, refreshMs);
      }
      paint();
    };

    apply();
    liveModeToggle.addEventListener("click", () => {
      liveMode = !liveMode;
      localStorage.setItem(key, String(liveMode));
      apply();
    });
  }

  const revealCards = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("in-view");
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.14 }
    );
    revealCards.forEach((card) => observer.observe(card));
  } else {
    revealCards.forEach((card) => card.classList.add("in-view"));
  }

  const countElements = document.querySelectorAll(".kpi-count[data-target]");
  countElements.forEach((el) => {
    const target = Number(el.dataset.target || 0);
    const duration = 950;
    const start = performance.now();
    const step = (now) => {
      const progress = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      el.textContent = Math.floor(target * eased).toLocaleString("en-IN");
      if (progress < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  });

  const orbEls = document.querySelectorAll(".orb");
  if (orbEls.length) {
    window.addEventListener("pointermove", (e) => {
      const x = (e.clientX / window.innerWidth - 0.5) * 20;
      const y = (e.clientY / window.innerHeight - 0.5) * 20;
      orbEls.forEach((orb, idx) => {
        const factor = idx === 0 ? 1 : -1;
        orb.style.transform = `translate(${factor * x}px, ${factor * y}px)`;
      });
    });
  }

  const setChartDefaults = () => {
    if (!window.Chart) return;
    const c = colors();
    window.Chart.defaults.color = c.muted;
    window.Chart.defaults.borderColor = "rgba(110,130,160,0.18)";
    window.Chart.defaults.font.family = "'Sora', sans-serif";
  };
  setChartDefaults();

  if (window.dashboardPayload && document.getElementById("riskChart") && window.Chart) {
    const c = colors();
    const canvas = document.getElementById("riskChart");
    const ctx = canvas.getContext("2d");
    const gradient = ctx.createLinearGradient(0, 0, 0, 220);
    gradient.addColorStop(0, "rgba(34, 211, 238, 0.36)");
    gradient.addColorStop(1, "rgba(34, 211, 238, 0.02)");
    const source = window.dashboardPayload;
    const hasCsvSeries =
      Array.isArray(source.csvs) &&
      source.csvs.length === source.labels.length &&
      source.csvs.length === source.totals.length;
    const supportedRanges = [7, 14, 30];
    const switchRoot = document.getElementById("riskRangeSwitch");
    const rangeButtons = switchRoot
      ? Array.from(switchRoot.querySelectorAll(".range-btn"))
      : [];

    const datasets = [
      {
        type: "line",
        label: "Total Scored",
        data: source.totals.slice(-7),
        borderColor: c.primary,
        backgroundColor: gradient,
        tension: 0.36,
        fill: true,
        borderWidth: 2.5,
        pointRadius: 3,
        pointHoverRadius: 5,
        pointBackgroundColor: c.primary,
      },
      {
        type: "bar",
        label: "High/Critical",
        data: source.highs.slice(-7),
        borderRadius: 9,
        backgroundColor: "rgba(255, 95, 134, 0.58)",
        borderColor: c.danger,
        borderWidth: 1.5,
        maxBarThickness: 20,
      },
    ];

    if (hasCsvSeries) {
      datasets.push({
        type: "line",
        label: "CSV Upload Scored",
        data: source.csvs.slice(-7),
        borderColor: c.warning,
        backgroundColor: "transparent",
        tension: 0.32,
        fill: false,
        borderWidth: 2.1,
        pointRadius: 2.5,
        pointHoverRadius: 4,
      });
    }

    const chart = new window.Chart(ctx, {
      data: {
        labels: source.labels.slice(-7),
        datasets,
      },
      options: {
        responsive: true,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { labels: { color: c.text } },
        },
        scales: {
          y: {
            ticks: { color: c.muted },
            grid: { color: c.cardStroke },
          },
          x: {
            ticks: { color: c.muted },
            grid: { color: "rgba(100,120,140,0.09)" },
          },
        },
      },
    });

    const applyRange = (days) => {
      const safeDays = supportedRanges.includes(days) ? days : 7;
      chart.data.labels = source.labels.slice(-safeDays);
      chart.data.datasets[0].data = source.totals.slice(-safeDays);
      chart.data.datasets[1].data = source.highs.slice(-safeDays);
      if (hasCsvSeries && chart.data.datasets[2]) {
        chart.data.datasets[2].data = source.csvs.slice(-safeDays);
      }
      chart.update();
      rangeButtons.forEach((btn) =>
        btn.classList.toggle("active", Number(btn.dataset.days) === safeDays)
      );
      localStorage.setItem("dashboard-risk-range", String(safeDays));
    };

    const stored = Number(localStorage.getItem("dashboard-risk-range"));
    applyRange(supportedRanges.includes(stored) ? stored : 7);
    rangeButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        applyRange(Number(btn.dataset.days));
      });
    });
  }

  if (window.dashboardBandPayload && document.getElementById("riskBandChart") && window.Chart) {
    const c = colors();
    const ctx = document.getElementById("riskBandChart");
    new window.Chart(ctx, {
      type: "doughnut",
      data: {
        labels: window.dashboardBandPayload.labels,
        datasets: [
          {
            data: window.dashboardBandPayload.values,
            borderWidth: 1.5,
            borderColor: "rgba(255,255,255,0.16)",
            backgroundColor: [c.success, c.warning, "#ff8d4a", c.danger],
          },
        ],
      },
      options: {
        plugins: { legend: { position: "bottom", labels: { color: c.text } } },
        cutout: "62%",
      },
    });
  }

  if (window.quickScorePayload && window.Chart) {
    const c = colors();
    const trendCanvas = document.getElementById("quickScoreTrend");
    if (trendCanvas) {
      const ctx = trendCanvas.getContext("2d");
      const gradient = ctx.createLinearGradient(0, 0, 0, 220);
      gradient.addColorStop(0, "rgba(43, 217, 159, 0.32)");
      gradient.addColorStop(1, "rgba(43, 217, 159, 0.02)");
      new window.Chart(ctx, {
        type: "line",
        data: {
          labels: window.quickScorePayload.labels,
          datasets: [
            {
              label: "Fraud Score",
              data: window.quickScorePayload.scores,
              borderColor: c.success,
              backgroundColor: gradient,
              fill: true,
              tension: 0.34,
              borderWidth: 2.5,
              pointRadius: 2.5,
            },
          ],
        },
        options: {
          responsive: true,
          plugins: { legend: { labels: { color: c.text } } },
          scales: {
            y: {
              suggestedMin: 0,
              suggestedMax: 1,
              ticks: { color: c.muted },
              grid: { color: c.cardStroke },
            },
            x: {
              ticks: { color: c.muted },
              grid: { color: "rgba(100,120,140,0.09)" },
            },
          },
        },
      });
    }

    const mixCanvas = document.getElementById("quickBandMix");
    if (mixCanvas) {
      new window.Chart(mixCanvas, {
        type: "polarArea",
        data: {
          labels: window.quickScorePayload.bandLabels,
          datasets: [
            {
              data: window.quickScorePayload.bandValues,
              backgroundColor: [
                "rgba(43, 217, 159, 0.48)",
                "rgba(255, 176, 46, 0.46)",
                "rgba(255, 141, 74, 0.46)",
                "rgba(255, 95, 134, 0.54)",
              ],
              borderColor: [
                c.success,
                c.warning,
                "#ff8d4a",
                c.danger,
              ],
              borderWidth: 1.4,
            },
          ],
        },
        options: {
          scales: {
            r: {
              ticks: { color: c.muted, backdropColor: "transparent" },
              grid: { color: c.cardStroke },
            },
          },
          plugins: {
            legend: { labels: { color: c.text } },
          },
        },
      });
    }
  }

  if (window.channelPayload && document.getElementById("channelRiskChart") && window.Chart) {
    const c = colors();
    const ctx = document.getElementById("channelRiskChart");
    new window.Chart(ctx, {
      type: "bar",
      data: {
        labels: window.channelPayload.labels,
        datasets: [
          {
            label: "Total Transactions",
            data: window.channelPayload.totals,
            borderRadius: 9,
            maxBarThickness: 24,
            borderWidth: 1.2,
            borderColor: c.primary,
            backgroundColor: "rgba(35, 209, 239, 0.56)",
          },
          {
            label: "High/Critical",
            data: window.channelPayload.highs,
            borderRadius: 9,
            maxBarThickness: 24,
            borderWidth: 1.2,
            borderColor: c.danger,
            backgroundColor: "rgba(255, 95, 134, 0.58)",
          },
        ],
      },
      options: {
        responsive: true,
        plugins: { legend: { labels: { color: c.text } } },
        scales: {
          y: {
            beginAtZero: true,
            ticks: { color: c.muted },
            grid: { color: c.cardStroke },
          },
          x: {
            ticks: { color: c.muted },
            grid: { color: "rgba(100,120,140,0.08)" },
          },
        },
      },
    });
  }

  const quickForm = document.getElementById("quickScoreForm");
  if (quickForm) {
    const makeId = (prefix) => `${prefix}-${Date.now().toString().slice(-8)}`;
    const quickProfileField = document.getElementById("quickFillProfile");
    const quickFillBar = document.querySelector(".quick-fill-bar");
    const presets = {
      low: {
        external_id: () => makeId("TXN-LOW"),
        customer_id: "CUST-LOW-2201",
        customer_name: "Aarav Gupta",
        amount: "1499.00",
        channel: "UPI",
        merchant: "FreshBasket",
        merchant_category: "GROCERY",
        state: "Maharashtra",
        city: "Mumbai",
        ip_address: "10.21.11.8",
        device_id: "DEV-LOW-55",
        previous_failed_attempts: "0",
        is_international: "0",
      },
      medium: { 
        external_id: function () { return makeId("TXN-MED"); }, 
        customer_id: "CUST-MED-4410", 
        customer_name: "Meera Patel", 
        amount: "12400.00", 
        channel: "CARD", 
        merchant: "MegaCart", 
        merchant_category: "E_COMMERCE", 
        state: "Karnataka", 
        city: "Bengaluru", 
        ip_address: "10.45.18.63", 
        device_id: "DEV-MED-44", 
        previous_failed_attempts: "1", 
        is_international: "0", 
      }, 
      high: {
        external_id: () => makeId("TXN-HIGH"),
        customer_id: "CUST-HIGH-3378",
        customer_name: "Nisha Arora",
        amount: "73500.00",
        channel: "CARD",
        merchant: "BetArena",
        merchant_category: "GAMBLING",
        state: "Delhi",
        city: "New Delhi",
        ip_address: "10.61.188.21",
        device_id: "DEV-HIGH-91",
        previous_failed_attempts: "5",
        is_international: "1",
      },

    };

    const flashField = (el) => {
      el.classList.remove("field-flash");
      void el.offsetWidth;
      el.classList.add("field-flash");
    };

    const setField = (name, value) => {
      const field = quickForm.querySelector(`[name="${name}"]`);
      if (!field) return;
      field.value = value;
      flashField(field);
    };

    const stagedFields = quickForm.querySelectorAll("label, button.btn.primary");
    stagedFields.forEach(function (el, idx) {
      el.style.setProperty("--quick-stagger", (idx * 40) + "ms");
      el.classList.add("quick-stagger");
    });
    requestAnimationFrame(function () {
      stagedFields.forEach(function (el) {
        el.classList.add("quick-stagger-in");
      });
    });

    const historyItems = document.querySelectorAll(".history-item");
    historyItems.forEach(function (item, idx) {
      item.style.setProperty("--history-delay", (idx * 70) + "ms");
      item.classList.add("history-item-animate");
    });

    document.querySelectorAll("[data-quick-fill]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const presetKey = btn.dataset.quickFill;
        if (quickProfileField) quickProfileField.value = presetKey;
        const preset = presets[presetKey];
        if (!preset) return;
        Object.entries(preset).forEach(([name, val]) => {
          setField(name, typeof val === "function" ? val() : val);
        });
        quickForm.classList.remove("quick-form-pulse");
        void quickForm.offsetWidth;
        quickForm.classList.add("quick-form-pulse");
        if (quickFillBar) {
          quickFillBar.classList.remove("fill-bar-pulse");
          void quickFillBar.offsetWidth;
          quickFillBar.classList.add("fill-bar-pulse");
        }
        btn.classList.remove("preset-active");
        void btn.offsetWidth;
        btn.classList.add("preset-active");
        setTimeout(function () { btn.classList.remove("preset-active"); }, 520);
      });
    });
  }
})();
