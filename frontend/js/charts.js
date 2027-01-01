/**
 * Cloudburst Early Warning & Alarm System - Sensor Telemetry Visualizer
 * Sprint 2: Display sensor data on dashboard (Rainfall, Pressure, Temp, Humidity)
 * Author: Jai Pal (Frontend Lead)
 */

(function () {
  'use strict';

  let telemetryChart = null;
  let currentMode = 'combined'; // 'combined' | 'rainfall' | 'pressure'

  // Rolling buffer: 30 minutes of 30-second packets
  const MAX_DATA_POINTS = 60;
  const SERIES = ['rainfall', 'pressure', 'temperature', 'humidity'];
  const chartData = { labels: [], rainfall: [], pressure: [], temperature: [], humidity: [] };
  let lastTimestamp = null;
  let loadNumber = 0;

  /**
   * Initialize Chart.js Instance
   */
  function initChart() {
    const canvas = document.getElementById('telemetryChart');
    if (!canvas) return;
    if (typeof Chart === 'undefined') {
      canvas.parentElement.textContent = 'Graphs need an internet connection to load Chart.js. Other panels still work.';
      return;
    }

    const ctx = canvas.getContext('2d');

    // Chart datasets configuration
    const datasets = [
      {
        label: 'Rainfall Rate (mm/h)',
        data: [...chartData.rainfall],
        borderColor: '#06b6d4',
        backgroundColor: 'rgba(6, 182, 212, 0.15)',
        borderWidth: 2.5,
        fill: true,
        tension: 0.35,
        yAxisID: 'yRain',
        pointRadius: 3,
        pointHoverRadius: 6
      },
      {
        label: 'Atmospheric Pressure (hPa)',
        data: [...chartData.pressure],
        borderColor: '#f59e0b',
        backgroundColor: 'transparent',
        borderWidth: 2,
        borderDash: [4, 4],
        tension: 0.25,
        yAxisID: 'yPressure',
        pointRadius: 3,
        pointHoverRadius: 6
      },
      {
        label: 'Relative Humidity (%)',
        data: [...chartData.humidity],
        borderColor: '#6366f1',
        backgroundColor: 'transparent',
        borderWidth: 1.5,
        tension: 0.3,
        yAxisID: 'yHumidity',
        pointRadius: 2,
        pointHoverRadius: 5
      }
    ];

    telemetryChart = new Chart(ctx, {
      type: 'line',
      data: {
        labels: chartData.labels,
        datasets: datasets
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: {
          duration: 450
        },
        interaction: {
          mode: 'index',
          intersect: false
        },
        plugins: {
          legend: {
            position: 'top',
            labels: {
              color: '#9ca3af',
              font: { size: 11, family: 'inherit' },
              boxWidth: 12
            }
          },
          tooltip: {
            backgroundColor: '#1f2937',
            titleColor: '#f9fafb',
            bodyColor: '#e5e7eb',
            borderColor: '#374151',
            borderWidth: 1,
            padding: 10
          }
        },
        scales: {
          x: {
            grid: { color: 'rgba(55, 65, 81, 0.3)' },
            ticks: { color: '#9ca3af', font: { size: 10 } }
          },
          yRain: {
            type: 'linear',
            position: 'left',
            title: { display: true, text: 'Rainfall (mm/h)', color: '#06b6d4', font: { size: 10 } },
            min: 0,
            suggestedMax: 20,
            grid: { color: 'rgba(55, 65, 81, 0.2)' },
            ticks: { color: '#06b6d4', font: { size: 10 } }
          },
          yPressure: {
            type: 'linear',
            position: 'right',
            title: { display: true, text: 'Pressure (hPa)', color: '#f59e0b', font: { size: 10 } },
            grace: 1,
            grid: { drawOnChartArea: false },
            ticks: { color: '#f59e0b', font: { size: 10 } }
          },
          yHumidity: {
            type: 'linear',
            position: 'right',
            display: false,
            min: 0,
            max: 100
          }
        }
      }
    });
  }

  /**
   * Append a reading. Missing values leave a gap in the line.
   */
  function appendDataPoint(label, rain, pressure, temp, humidity) {
    const clean = value => (value === null || value === undefined || !Number.isFinite(Number(value)) ? null : Number(value));
    chartData.labels.push(label);
    [rain, pressure, temp, humidity].forEach((value, i) => chartData[SERIES[i]].push(clean(value)));
    if (chartData.labels.length > MAX_DATA_POINTS) Object.values(chartData).forEach(list => list.shift());
    redraw();
  }

  function timeLabel(timestamp) {
    return new Date(timestamp).toLocaleTimeString('en-IN', {
      hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false, timeZone: 'Asia/Kolkata'
    });
  }

  /**
   * Add live telemetry once. Polling can return the same reading several times.
   */
  function addReading(reading) {
    if (!reading.timestamp || (lastTimestamp && Date.parse(reading.timestamp) <= Date.parse(lastTimestamp))) return;
    lastTimestamp = reading.timestamp;
    appendDataPoint(timeLabel(reading.timestamp), reading.rainfallRate, reading.pressure, reading.temperature, reading.humidity);
  }

  function redraw() {
    if (!telemetryChart) return;
    telemetryChart.data.labels = [...chartData.labels];
    telemetryChart.data.datasets[0].data = [...chartData.rainfall];
    telemetryChart.data.datasets[1].data = [...chartData.pressure];
    telemetryChart.data.datasets[2].data = [...chartData.humidity];
    telemetryChart.update('none');
  }

  function clear() {
    Object.values(chartData).forEach(list => { list.length = 0; });
    lastTimestamp = null;
    redraw();
  }

  /**
   * Switch chart filter view (All vs Rainfall vs Pressure)
   */
  function switchView(mode) {
    if (!telemetryChart) return;
    currentMode = mode;

    document.querySelectorAll('.btn-chart-toggle').forEach(btn => btn.classList.remove('active'));

    if (mode === 'combined') {
      document.getElementById('btnToggleCombined')?.classList.add('active');
      telemetryChart.data.datasets[0].hidden = false;
      telemetryChart.data.datasets[1].hidden = false;
      telemetryChart.data.datasets[2].hidden = false;
    } else if (mode === 'rainfall') {
      document.getElementById('btnToggleRain')?.classList.add('active');
      telemetryChart.data.datasets[0].hidden = false;
      telemetryChart.data.datasets[1].hidden = true;
      telemetryChart.data.datasets[2].hidden = true;
    } else if (mode === 'pressure') {
      document.getElementById('btnTogglePressure')?.classList.add('active');
      telemetryChart.data.datasets[0].hidden = true;
      telemetryChart.data.datasets[1].hidden = false;
      telemetryChart.data.datasets[2].hidden = true;
    }

    telemetryChart.update();
  }

  /**
   * Show the stored history of a station
   */
  async function loadStationData(stationId) {
    const request = ++loadNumber;
    clear();
    const rows = await window.BackendAPI?.fetchHistory(stationId, MAX_DATA_POINTS);
    if (!rows || request !== loadNumber || window.SimulationEngine?.isActive()) return;
    clear();
    rows.forEach(r => addReading({
      timestamp: r.recorded_at, rainfallRate: r.rainfall_rate, pressure: r.pressure,
      temperature: r.temperature, humidity: r.humidity
    }));
  }

  window.TelemetryCharts = {
    initChart,
    appendDataPoint,
    addReading,
    clear,
    switchView,
    loadStationData,
    getData: () => chartData
  };

  document.addEventListener('DOMContentLoaded', () => {
    // Slight delay to ensure canvas context is measured properly
    setTimeout(() => {
      initChart();
      loadStationData(window.App.getState().activeStationId);
    }, 50);
  });
})();
