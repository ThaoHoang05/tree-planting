// Biểu đồ đường HiDPI bằng Canvas 2D thuần (không phụ thuộc CDN ngoài).
(function () {
  function formatTimeShort(unixSec) {
    const d = new Date(unixSec * 1000);
    return d.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit", hour12: false });
  }

  function formatDateTime(unixSec) {
    const d = new Date(unixSec * 1000);
    return d.toLocaleString("vi-VN", {
      day: "2-digit",
      month: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    });
  }

  function createChart(canvas, tooltipEl, emptyEl, legendEl) {
    const ctx = canvas.getContext("2d");
    let currentPoints = [];
    let currentSeries = [];
    let currentUnit = "%";
    let hoverIdx = -1;
    let layout = null;

    function getSeriesConfig(rows, kind, autoCfg) {
      // rows từ backend là mới nhất trước -> đảo ngược cho trục X từ cũ đến mới
      const points = [...rows].reverse();
      if (kind === "soil") {
        return {
          points,
          unit: "%",
          minY: 0,
          maxY: 100,
          guides: autoCfg
            ? [
                { value: autoCfg.soilOnPct, color: "#cf6e28", label: `Bật ${autoCfg.soilOnPct}%` },
                { value: autoCfg.soilOffPct, color: "#1f5f3b", label: `Tắt ${autoCfg.soilOffPct}%` },
              ]
            : [],
          series: [
            {
              key: "soilPct",
              label: "Độ ẩm đất",
              color: "#2b7a4b",
              fill: "rgba(43, 122, 75, 0.12)",
              unit: "%",
              getValue: (p) => (p.soilOk === false ? null : p.soilPct),
            },
          ],
        };
      }
      if (kind === "light") {
        return {
          points,
          unit: "%",
          minY: 0,
          maxY: 100,
          guides: [],
          series: [
            {
              key: "lightPct",
              label: "Ánh sáng",
              color: "#4d9e69",
              fill: "rgba(92, 179, 125, 0.14)",
              unit: "%",
              getValue: (p) => p.lightPct,
            },
          ],
        };
      }
      // env: nhiệt độ & độ ẩm không khí
      return {
        points,
        unit: "",
        minY: 0,
        maxY: 100,
        guides: [],
        series: [
          {
            key: "hum",
            label: "Độ ẩm không khí (%)",
            color: "#3f93b5",
            fill: "rgba(63, 147, 181, 0.08)",
            unit: "%",
            getValue: (p) => (p.dhtOk === false ? null : p.hum),
          },
          {
            key: "temp",
            label: "Nhiệt độ (°C)",
            color: "#2b7a4b",
            fill: null,
            unit: "°C",
            getValue: (p) => (p.dhtOk === false ? null : p.temp),
          },
        ],
      };
    }

    function renderLegend(series, guides) {
      const items = series.map(
        (s) =>
          `<span class="legend-item"><span class="legend-swatch" style="background:${s.color}"></span>${s.label}</span>`
      );
      for (const g of guides) {
        items.push(
          `<span class="legend-item"><span class="legend-swatch" style="border-top:2px dashed ${g.color};background:transparent;height:0"></span>${g.label}</span>`
        );
      }
      legendEl.innerHTML = items.join("");
    }

    function draw(rows, kind, autoCfg) {
      const config = getSeriesConfig(rows || [], kind, autoCfg);
      currentPoints = config.points;
      currentSeries = config.series;
      currentUnit = config.unit;

      renderLegend(config.series, config.guides);

      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const rect = canvas.parentElement.getBoundingClientRect();
      const width = Math.max(260, Math.floor(rect.width));
      const height = Math.max(200, Math.floor(rect.height));

      canvas.width = width * dpr;
      canvas.height = height * dpr;
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);

      if (!currentPoints.length) {
        emptyEl.classList.remove("hidden");
        tooltipEl.classList.add("hidden");
        layout = null;
        return;
      }
      emptyEl.classList.add("hidden");

      const pad = { top: 18, right: 16, bottom: 28, left: 40 };
      const plotW = width - pad.left - pad.right;
      const plotH = height - pad.top - pad.bottom;

      const minY = config.minY;
      const maxY = config.maxY;
      const xOf = (i) =>
        currentPoints.length === 1 ? pad.left + plotW / 2 : pad.left + (i / (currentPoints.length - 1)) * plotW;
      const yOf = (v) => pad.top + (1 - (v - minY) / (maxY - minY)) * plotH;

      layout = { pad, plotW, plotH, width, height, xOf, yOf };

      // Lưới ngang
      ctx.font = '11px "Be Vietnam Pro", "Segoe UI", system-ui, sans-serif';
      ctx.textAlign = "right";
      ctx.textBaseline = "middle";
      const ticks = 4;
      for (let i = 0; i <= ticks; i++) {
        const val = minY + ((maxY - minY) * i) / ticks;
        const y = yOf(val);
        ctx.strokeStyle = "#e8f0ea";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(pad.left, y);
        ctx.lineTo(width - pad.right, y);
        ctx.stroke();

        ctx.fillStyle = "#7c9285";
        ctx.fillText(`${Math.round(val)}${currentUnit}`, pad.left - 8, y);
      }

      // Đường ngưỡng (guides)
      for (const g of config.guides) {
        const gy = yOf(g.value);
        ctx.save();
        ctx.strokeStyle = g.color;
        ctx.setLineDash([5, 4]);
        ctx.lineWidth = 1.3;
        ctx.globalAlpha = 0.75;
        ctx.beginPath();
        ctx.moveTo(pad.left, gy);
        ctx.lineTo(width - pad.right, gy);
        ctx.stroke();
        ctx.restore();
      }

      // Vẽ từng series
      for (const s of config.series) {
        const coords = [];
        for (let i = 0; i < currentPoints.length; i++) {
          const val = s.getValue(currentPoints[i]);
          if (val !== null && val !== undefined && !Number.isNaN(val)) {
            coords.push({ i, x: xOf(i), y: yOf(Math.max(minY, Math.min(maxY, val))), v: val });
          } else {
            coords.push(null);
          }
        }

        // Vùng tô mờ
        if (s.fill) {
          let seg = [];
          const flushFill = () => {
            if (seg.length < 2) {
              seg = [];
              return;
            }
            ctx.beginPath();
            ctx.moveTo(seg[0].x, pad.top + plotH);
            for (const c of seg) ctx.lineTo(c.x, c.y);
            ctx.lineTo(seg[seg.length - 1].x, pad.top + plotH);
            ctx.closePath();
            ctx.fillStyle = s.fill;
            ctx.fill();
            seg = [];
          };
          for (const c of coords) {
            if (c) seg.push(c);
            else flushFill();
          }
          flushFill();
        }

        // Đường line
        ctx.strokeStyle = s.color;
        ctx.lineWidth = 2.2;
        ctx.lineJoin = "round";
        ctx.lineCap = "round";
        ctx.beginPath();
        let started = false;
        for (const c of coords) {
          if (!c) {
            started = false;
            continue;
          }
          if (!started) {
            ctx.moveTo(c.x, c.y);
            started = true;
          } else {
            ctx.lineTo(c.x, c.y);
          }
        }
        ctx.stroke();

        // Chấm tròn nếu ít điểm hoặc đang hover
        const drawAllDots = currentPoints.length <= 16;
        for (const c of coords) {
          if (!c) continue;
          if (drawAllDots || c.i === hoverIdx) {
            ctx.beginPath();
            ctx.arc(c.x, c.y, c.i === hoverIdx ? 4.5 : 2.8, 0, Math.PI * 2);
            ctx.fillStyle = "#fff";
            ctx.fill();
            ctx.lineWidth = 2;
            ctx.strokeStyle = s.color;
            ctx.stroke();
          }
        }
      }

      // Nhãn trục X
      ctx.fillStyle = "#7c9285";
      ctx.textAlign = "center";
      ctx.textBaseline = "top";
      const labelCount = Math.min(6, currentPoints.length);
      const step = labelCount <= 1 ? 1 : (currentPoints.length - 1) / (labelCount - 1);
      for (let k = 0; k < labelCount; k++) {
        const idx = Math.round(k * step);
        const p = currentPoints[idx];
        if (!p) continue;
        ctx.fillText(formatTimeShort(p.updatedAt), xOf(idx), pad.top + plotH + 8);
      }

      // Đường dọc khi hover
      if (hoverIdx >= 0 && hoverIdx < currentPoints.length) {
        const hx = xOf(hoverIdx);
        ctx.save();
        ctx.strokeStyle = "#b5c9bc";
        ctx.setLineDash([3, 3]);
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(hx, pad.top);
        ctx.lineTo(hx, pad.top + plotH);
        ctx.stroke();
        ctx.restore();
      }
    }

    let lastArgs = [[], "soil", null];

    function handleMove(ev) {
      if (!layout || !currentPoints.length) return;
      const rect = canvas.getBoundingClientRect();
      const mx = ev.clientX - rect.left;
      const rel = Math.max(0, Math.min(1, (mx - layout.pad.left) / layout.plotW));
      const idx =
        currentPoints.length === 1 ? 0 : Math.round(rel * (currentPoints.length - 1));
      if (idx !== hoverIdx) {
        hoverIdx = idx;
        draw(...lastArgs);
      }

      const pt = currentPoints[idx];
      if (!pt) return;
      const lines = [`<strong>${formatDateTime(pt.updatedAt)}</strong>`];
      for (const s of currentSeries) {
        const v = s.getValue(pt);
        lines.push(`${s.label}: ${v === null || v === undefined ? "—" : v + s.unit}`);
      }
      tooltipEl.innerHTML = lines.join("<br>");
      tooltipEl.classList.remove("hidden");

      const tx = layout.xOf(idx);
      const placeLeft = tx > layout.width * 0.65;
      tooltipEl.style.left = placeLeft ? `${Math.max(8, tx - 145)}px` : `${tx + 12}px`;
      tooltipEl.style.top = `14px`;
    }

    function handleLeave() {
      if (hoverIdx !== -1) {
        hoverIdx = -1;
        draw(...lastArgs);
      }
      tooltipEl.classList.add("hidden");
    }

    canvas.addEventListener("mousemove", handleMove);
    canvas.addEventListener("mouseleave", handleLeave);

    window.addEventListener("resize", () => {
      if (lastArgs[0] && lastArgs[0].length) {
        draw(...lastArgs);
      }
    });

    return {
      update(rows, kind, autoCfg) {
        lastArgs = [rows, kind, autoCfg];
        hoverIdx = -1;
        draw(...lastArgs);
      },
    };
  }

  window.GreenFlowChart = { createChart };
})();
