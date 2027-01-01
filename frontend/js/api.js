/**
 * Cloudburst Early Warning & Alarm System - Backend Integration Service
 * Sprint 5: Connect dashboard with backend (fetch and display real-time data from backend)
 * Author: Jai Pal (Frontend Lead)
 */

(function () {
  'use strict';

  // FastAPI Backend Configuration
  const API_CONFIG = {
    // Override with <meta name="api-base" content="https://host/api/v1">.
    baseUrl: document.querySelector('meta[name="api-base"]')?.content
      || `http://${window.location.hostname || 'localhost'}:8000/api/v1`,
    pollIntervalMs: 5000,
    retryDelayMs: 3000,
    timeoutMs: 4000
  };

  let pollTimer = null;
  let isBackendConnected = false;
  let lastFetch = { noData: false };
  let syncing = false;
  let historyShown = false;

  /**
   * Safe fetch with timeout
   */
  async function fetchWithTimeout(resource, options = {}) {
    const { timeout = API_CONFIG.timeoutMs } = options;
    const controller = new AbortController();
    const id = setTimeout(() => controller.abort(), timeout);

    try {
      const response = await fetch(resource, {
        ...options,
        signal: controller.signal
      });
      clearTimeout(id);
      return response;
    } catch (err) {
      clearTimeout(id);
      throw err;
    }
  }

  async function getJson(path, options) {
    const res = await fetchWithTimeout(`${API_CONFIG.baseUrl}${path}`, options);
    if (!res.ok) {
      const error = new Error(`HTTP error ${res.status}`);
      error.status = res.status;
      throw error;
    }
    return res.json();
  }

  /**
   * Latest reading, or null. "noData" separates a silent station from an unreachable server.
   */
  async function fetchLatestTelemetry(stationId) {
    lastFetch = { noData: false };
    try {
      const data = await getJson(`/sensors/latest?station_id=${encodeURIComponent(stationId)}`);
      setConnectionStatus(true, 'Backend connected');
      return data;
    } catch (err) {
      if (err.status === 404) {
        lastFetch = { noData: true };
        setConnectionStatus(true, 'Backend connected - station has no data');
      } else {
        setConnectionStatus(false, 'Backend unreachable - not live');
      }
      return null;
    }
  }

  const orNull = promise => promise.catch(() => null);
  const fetchActiveAlerts = () => orNull(getJson('/alerts/active'));
  const fetchPredictionStatus = id => orNull(getJson(`/predict/status?station_id=${encodeURIComponent(id)}`));
  const fetchHistory = (id, limit = 60) => orNull(getJson(`/sensors/history?station_id=${encodeURIComponent(id)}&limit=${limit}`));
  const fetchStations = () => orNull(getJson('/stations'));
  const fetchAlertHistory = (limit = 10) => orNull(getJson(`/alerts/history?limit=${limit}`));
  const fetchHourlyRain = (id, hours) => orNull(getJson(`/sensors/summary?station_id=${encodeURIComponent(id)}&hours=${hours}`));
  const exportUrl = id => `${API_CONFIG.baseUrl}/sensors/export.csv?station_id=${encodeURIComponent(id)}`;

  /**
   * Tell the backend that an operator has seen the alert. Returns false when it was not saved.
   */
  async function acknowledgeAlert(alertId) {
    return (await orNull(getJson(`/alerts/${encodeURIComponent(alertId)}/ack`, { method: 'POST' }))) !== null;
  }

  /**
   * Update Network Badge UI
   */
  function setConnectionStatus(connected, message) {
    isBackendConnected = connected;
    const badge = document.getElementById('networkBadge');
    const text = document.getElementById('networkText');

    if (badge && text) {
      if (connected) {
        badge.className = 'network-badge';
        text.textContent = message || 'FastAPI Backend: Live';
      } else {
        badge.className = 'network-badge offline';
        text.textContent = message || 'Offline / Poor Connectivity';
      }
    }
  }

  /**
   * One update of every live panel for the selected station
   */
  async function syncCycle() {
    if (syncing || window.SimulationEngine?.isActive()) return;
    syncing = true;
    const station = window.App.getState().activeStationId;
    const outdated = () =>
      window.App.getState().activeStationId !== station || window.SimulationEngine?.isActive();
    try {
      const telemetry = await fetchLatestTelemetry(station);
      const silent = lastFetch.noData;
      if (outdated()) return;
      if (telemetry) {
        window.SensorHealth?.recordTelemetry(station, telemetry);
        window.App.updateKpiCards(telemetry);
        window.TelemetryCharts?.addReading(telemetry);
      } else if (silent) {
        window.App.clearReadings();
      }

      const [prediction, alerts, stations] = await Promise.all([
        fetchPredictionStatus(station), fetchActiveAlerts(), fetchStations()
      ]);
      if (outdated()) return;
      window.RiskGauge?.updateRisk(
        prediction ? prediction.probability : null, prediction?.factors, prediction?.risk_level || 'UNKNOWN'
      );
      if (alerts) window.AlertsManager?.syncAlerts(alerts);
      if (stations) {
        window.App.updateStationStates(stations);
        window.SensorHealth?.recordDevice(station, stations.find(s => s.id === station)?.device);
        window.App.updateCalibration(stations.find(s => s.id === station));
      }
      window.RainHistory?.refresh(station);
      if (!historyShown && alerts) {
        const past = await fetchAlertHistory();
        if (past && !historyShown) {
          historyShown = true;
          window.AlertsManager?.showPastAlerts(past);
        }
      }
    } finally {
      syncing = false;
      // The station was changed during this cycle, so load the new one now.
      if (window.App.getState().activeStationId !== station) syncCycle();
    }
  }

  /**
   * Start background polling synchronization
   */
  function startSync() {
    if (pollTimer) clearInterval(pollTimer);
    syncCycle(); // immediate first try
    pollTimer = setInterval(syncCycle, API_CONFIG.pollIntervalMs);
  }

  function stopSync() {
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  window.BackendAPI = {
    fetchLatestTelemetry,
    fetchActiveAlerts,
    fetchPredictionStatus,
    fetchHistory,
    fetchHourlyRain,
    exportUrl,
    acknowledgeAlert,
    syncNow: syncCycle,
    startSync,
    stopSync,
    setConnectionStatus,
    isConnected: () => isBackendConnected
  };

  document.addEventListener('DOMContentLoaded', () => {
    // Start background sync
    startSync();
  });
})();
