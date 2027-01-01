/**
 * Hourly rain totals from the backend, and the CSV download link.
 * An hour without readings is shown as "no data", because it is not the same as no rain.
 */
(function () {
  'use strict';

  const HOURS = 24;
  const HOUR_MS = 3600000;
  const REFRESH_MS = 60000;
  let chart = null;
  let shownStation = null;
  let loadedAt = 0;

  /** One entry for each of the last 24 hours. rain is null when nothing was received. */
  function fillHours(rows, now = Date.now()) {
    const byHour = new Map(rows.map(r => [Date.parse(r.hour), r.rain_mm]));
    const current = Math.floor(now / HOUR_MS) * HOUR_MS;
    return Array.from({ length: HOURS }, (_, i) => {
      const hour = current - (HOURS - 1 - i) * HOUR_MS;
      return { hour, rain: byHour.has(hour) ? byHour.get(hour) : null };
    });
  }

  const label = time => new Date(time).toLocaleTimeString('en-IN', {
    hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Kolkata'
  });

  function draw(hours) {
    const canvas = document.getElementById('hourlyRainChart');
    if (!canvas || typeof Chart === 'undefined') return;
    if (!chart) {
      chart = new Chart(canvas.getContext('2d'), {
        type: 'bar',
        data: { labels: [], datasets: [{ label: 'Rain (mm)', data: [], backgroundColor: '#06b6d4', borderRadius: 4 }] },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { grid: { display: false }, ticks: { color: '#9ca3af', font: { size: 10 } }, title: { display: true, text: 'Hour starting (IST)', color: '#9ca3af' } },
            y: { beginAtZero: true, suggestedMax: 5, ticks: { color: '#9ca3af' }, title: { display: true, text: 'Rain (mm)', color: '#9ca3af' } }
          }
        }
      });
    }
    chart.data.labels = hours.map(h => label(h.hour));
    chart.data.datasets[0].data = hours.map(h => h.rain);
    chart.update('none');
  }

  function show(rows) {
    const total = document.getElementById('rainHistoryTotal');
    const note = document.getElementById('rainHistoryNote');
    if (!rows) {
      if (total) total.textContent = '--';
      if (note) note.textContent = 'The rain history could not be loaded.';
      draw(fillHours([]));
      return;
    }
    const hours = fillHours(rows);
    const known = hours.filter(h => h.rain !== null);
    if (total) total.textContent = known.length ? `${known.reduce((sum, h) => sum + h.rain, 0).toFixed(1)} mm` : '--';
    if (note) {
      note.textContent = known.length === HOURS ? ''
        : `Readings were received in ${known.length} of ${HOURS} hours. Empty hours mean no data, not dry weather.`;
    }
    draw(hours);
  }

  /** Called on every dashboard update. Loads only for a new station or once a minute. */
  async function refresh(station) {
    if (station === shownStation && Date.now() - loadedAt < REFRESH_MS) return;
    shownStation = station;
    loadedAt = Date.now();
    const link = document.getElementById('btnExportCsv');
    if (link) link.href = window.BackendAPI.exportUrl(station);
    const rows = await window.BackendAPI.fetchHourlyRain(station, HOURS);
    if (station === shownStation) show(rows);
  }

  window.RainHistory = { refresh, fillHours };
})();
