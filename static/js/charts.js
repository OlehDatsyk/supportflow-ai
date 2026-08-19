/* SupportFlow AI - chart helpers | Was made by Oleh Datsyk
 * Thin wrapper over Chart.js that applies the app's validated categorical
 * palette explicitly (never Chart.js's default rainbow cycling), keeps a
 * fixed hue order, and always renders a plain-HTML legend with visible
 * text labels alongside the swatches (identity is never color-alone). */

const SF_PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#4a3aa7", "#e34948"];
const SF_MUTED = "#c3c2b7";

Chart.defaults.font.family = "system-ui, -apple-system, 'Segoe UI', sans-serif";
Chart.defaults.color = "#52514e";
Chart.defaults.borderColor = "#e1e0d9";

function sfColorFor(index) {
  return index < SF_PALETTE.length ? SF_PALETTE[index] : SF_MUTED;
}

function sfRenderLegend(containerEl, labels) {
  if (!containerEl) return;
  containerEl.innerHTML = labels.map((label, i) => `
    <div class="legend-item">
      <span class="legend-swatch" style="background:${sfColorFor(i)}"></span>
      <span>${sfEscape(label)}</span>
    </div>
  `).join("");
}

function sfEscape(str) {
  const div = document.createElement("div");
  div.textContent = str == null ? "" : String(str);
  return div.innerHTML;
}

const sfChartInstances = {};

function sfDestroyChart(canvasId) {
  if (sfChartInstances[canvasId]) {
    sfChartInstances[canvasId].destroy();
    delete sfChartInstances[canvasId];
  }
}

/** Renders a horizontal bar chart for "count by label" style data. */
function sfRenderBarChart(canvasId, items, legendId) {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  sfDestroyChart(canvasId);

  const labels = items.map(i => i.label);
  const values = items.map(i => i.count);
  const colors = items.map((_, i) => sfColorFor(i));

  sfChartInstances[canvasId] = new Chart(canvas, {
    type: "bar",
    data: {
      labels,
      datasets: [{
        data: values,
        backgroundColor: colors,
        borderRadius: 4,
        maxBarThickness: 28,
      }],
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: "#14151a",
          padding: 10,
          titleFont: { weight: "700" },
          callbacks: { label: (ctx) => ` ${ctx.parsed.x} ticket${ctx.parsed.x === 1 ? "" : "s"}` },
        },
      },
      scales: {
        x: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: "#e1e0d9" } },
        y: { grid: { display: false } },
      },
    },
  });

  if (legendId) sfRenderLegend(document.getElementById(legendId), labels);
}

/** Renders a doughnut chart, used for provider usage share. */
function sfRenderDoughnutChart(canvasId, items, legendId) {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  sfDestroyChart(canvasId);

  const labels = items.map(i => i.label);
  const values = items.map(i => i.count);
  const colors = items.map((_, i) => sfColorFor(i));

  sfChartInstances[canvasId] = new Chart(canvas, {
    type: "doughnut",
    data: { labels, datasets: [{ data: values, backgroundColor: colors, borderWidth: 2, borderColor: "#ffffff" }] },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: "62%",
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: "#14151a",
          padding: 10,
          callbacks: { label: (ctx) => ` ${ctx.label}: ${ctx.parsed} call${ctx.parsed === 1 ? "" : "s"}` },
        },
      },
    },
  });

  if (legendId) sfRenderLegend(document.getElementById(legendId), labels);
}
