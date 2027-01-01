/**
 * Cloudburst Early Warning & Alarm System - Main Application Controller
 * Author: Jai Pal (Frontend Lead)
 * Project ID: SKIT/AI/2023-2027/09
 */

(function () {
  'use strict';

  // Mountain Sensor Stations Configuration
  const STATIONS = [
    {
      id: 'STN-01',
      name: 'Station-01 (Mussoorie Ridge)',
      altitude: '2,005 m ASL',
      coords: '30.4598° N, 78.0644° E'
    },
    {
      id: 'STN-02',
      name: 'Station-02 (Kedarnath Valley)',
      altitude: '3,583 m ASL',
      coords: '30.7346° N, 79.0669° E'
    },
    {
      id: 'STN-03',
      name: 'Station-03 (Shimla Peak)',
      altitude: '2,276 m ASL',
      coords: '31.1048° N, 77.1734° E'
    },
    {
      id: 'STN-04',
      name: 'Station-04 (Nainital Slopes)',
      altitude: '2,084 m ASL',
      coords: '29.3919° N, 79.4542° E'
    }
  ];

  // Application State
  const AppState = {
    activeStationId: 'STN-01',
    isOnline: true,
    lastSyncTime: new Date(),
    currentReadings: {}
  };

  /**
   * Initialize Station Navigation Tabs
   */
  function initStationTabs() {
    const container = document.getElementById('stationTabsContainer');
    if (!container) return;
    container.innerHTML = '';

    STATIONS.forEach((station) => {
      const tab = document.createElement('button');
      tab.className = `station-tab ${station.id === AppState.activeStationId ? 'active' : ''}`;
      tab.id = `tab-${station.id}`;
      tab.innerHTML = `
        <span class="tab-status-dot"></span>
        <span>${station.name.split(' (')[0]}</span>
      `;
      tab.onclick = () => switchStation(station.id);
      container.appendChild(tab);
    });
  }

  /**
   * Switch the active monitored station
   */
  function switchStation(stationId) {
    AppState.activeStationId = stationId;
    const station = STATIONS.find(s => s.id === stationId);
    if (!station) return;

    // Update active tab styling
    document.querySelectorAll('.station-tab').forEach(t => t.classList.remove('active'));
    const activeTab = document.getElementById(`tab-${stationId}`);
    if (activeTab) activeTab.classList.add('active');

    // Update metadata card
    const metaName = document.getElementById('metaStationName');
    const metaAlt = document.getElementById('metaAltitude');
    const metaCoords = document.getElementById('metaCoords');
    const metaSignal = document.getElementById('metaSignal');
    const metaBattery = document.getElementById('nodeBattery');
    const chartStation = document.getElementById('chartStationName');

    if (metaName) metaName.textContent = station.name;
    if (metaAlt) metaAlt.textContent = station.altitude;
    if (metaCoords) metaCoords.textContent = station.coords;
    if (metaSignal) metaSignal.textContent = '--';
    if (metaBattery) metaBattery.textContent = '🔋 Battery: --';
    if (chartStation) chartStation.textContent = station.name.split(' (')[0];

    // Trigger chart reset / reload for selected station
    if (window.TelemetryCharts) {
      window.TelemetryCharts.loadStationData(stationId);
    }
    clearReadings();
    window.BackendAPI?.syncNow();
  }

  /**
   * Colour each station dot by its real state: live, stale, offline or unavailable
   */
  function updateStationStates(stations) {
    stations.forEach(({ id, state }) => {
      const tab = document.getElementById(`tab-${id}`);
      if (!tab) return;
      tab.classList.remove('live', 'stale', 'offline', 'unavailable');
      tab.classList.add(state);
      tab.title = `Data: ${state}`;
    });
  }

  /**
   * Show whether the rain gauge has been bench-calibrated
   */
  function updateCalibration(station) {
    const known = station && Number.isFinite(station.mm_per_tip);
    setText('metaCalibration', known
      ? `${station.mm_per_tip} mm per tip (${station.calibrated ? 'calibrated' : 'default, not calibrated'})`
      : '--');
  }

  /**
   * Update the live digital clock and date
   */
  function updateClock() {
    const now = new Date();
    const timeStr = now.toLocaleTimeString('en-IN', { hour12: false }) + ' IST';
    const dateStr = now.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });

    const clockTime = document.getElementById('liveClock');
    const clockDate = document.getElementById('liveDate');
    if (clockTime) clockTime.textContent = timeStr;
    if (clockDate) clockDate.textContent = dateStr;
  }

  /**
   * Format a reading. Missing or invalid values show "--", never "undefined" or "NaN".
   */
  function formatValue(value, digits, unit = '') {
    if (value === null || value === undefined || value === '') return '--';
    const number = Number(value);
    return Number.isFinite(number) ? `${number.toFixed(digits)}${unit}` : '--';
  }

  function setText(id, text) {
    const element = document.getElementById(id);
    if (element) element.textContent = text;
  }

  function setBadge(id, value, levels, normalText) {
    const badge = document.getElementById(id);
    if (!badge) return;
    if (formatValue(value, 1) === '--') {
      badge.className = 'kpi-badge trend-stable';
      badge.textContent = 'NO DATA';
      return;
    }
    const match = levels.find(([test]) => test(Number(value)));
    badge.className = `kpi-badge ${match ? match[2] : 'trend-stable'}`;
    badge.textContent = match ? match[1] : normalText;
  }

  /**
   * Update KPI card displays with fresh telemetry readings
   */
  function updateKpiCards(data) {
    if (!data) return;
    setText('valRainfall', formatValue(data.rainfallRate, 1));
    setText('valRainAccum', formatValue(data.rainAccum1h, 1, ' mm'));
    setBadge('badgeRainTrend', data.rainfallRate,
      [[v => v > 50, 'TORRENTIAL', 'trend-up'], [v => v > 15, 'HEAVY', 'trend-up']], 'STABLE');

    setText('valPressure', formatValue(data.pressure, 1));
    setText('valPressureDrop', formatValue(data.pressureDropRate, 1, ' hPa/h'));
    setBadge('badgePressureTrend', data.pressureDropRate,
      [[v => v < -3.0, 'RAPID FALL', 'trend-up'], [v => v < -1.5, 'FALLING', 'trend-down']], 'NORMAL');

    setText('valTemp', formatValue(data.temperature, 1));
    setText('valDewPoint', formatValue(data.dewPoint, 1, ' °C'));
    setBadge('badgeTempTrend', data.temperature, [], 'RECEIVED');

    setText('valHumidity', formatValue(data.humidity, 0));
    const humidity = formatValue(data.humidity, 0);
    setText('valVaporSat', humidity === '--' ? '--' : data.humidity > 95 ? 'Saturated' : data.humidity > 80 ? 'High' : 'Moderate');
    setBadge('badgeHumidityTrend', data.humidity, [[v => v > 95, 'SATURATED', 'trend-up']], 'RECEIVED');

    setText('metaSignal', data.signal || '--');
    setText('nodeBattery', `🔋 Battery: ${data.battery || '--'}`);
    AppState.currentReadings = { ...data };
  }

  /**
   * Blank the cards when a station has sent nothing, so old values are not mistaken for its own.
   */
  function clearReadings() {
    updateKpiCards({});
  }

  // Application Bootstrapping
  function init() {
    initStationTabs();
    updateClock();
    setInterval(updateClock, 1000);

    clearReadings();
  }

  window.App = {
    getState: () => AppState,
    getStations: () => STATIONS,
    updateKpiCards,
    clearReadings,
    updateStationStates,
    updateCalibration,
    formatValue,
    switchStation
  };

  document.addEventListener('DOMContentLoaded', init);
})();
