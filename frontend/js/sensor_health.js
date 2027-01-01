/**
 * Cloudburst Early Warning & Alarm System
 * Sensor Data Freshness Monitoring
 * Module: Frontend
 * Date: 25 December 2026
 */

(function () {
  'use strict';

  const CONFIG = {
    staleAfterMs: 90000,
    offlineAfterMs: 300000,
    refreshIntervalMs: 1000,
    futureToleranceMs: 5000
  };

  const stationReadings = new Map();
  const deviceReports = new Map();

  function recordTelemetry(stationId, telemetry) {
    if (!stationId || !telemetry) return false;

    const timestamp = telemetry.timestamp;

    if (typeof timestamp !== 'string' ||
        !/(Z|[+-]\d{2}:\d{2})$/i.test(timestamp)) {
      return false;
    }

    const recordedAt = Date.parse(timestamp);

    if (!Number.isFinite(recordedAt) ||
        recordedAt > Date.now() + CONFIG.futureToleranceMs) {
      return false;
    }

    const previous = stationReadings.get(stationId);

    if (previous && recordedAt < previous.recordedAt) {
      return false;
    }

    stationReadings.set(stationId, {
      recordedAt,
      receivedAt: Date.now()
    });

    renderStatus();
    return true;
  }

  function recordDevice(stationId, device) {
    if (device) deviceReports.set(stationId, device);
    else deviceReports.delete(stationId);
    renderStatus();
  }

  function getStatus(stationId) {
    const reading = stationReadings.get(stationId);

    if (!reading) {
      return {
        state: 'UNAVAILABLE',
        ageSeconds: null,
        recordedAt: null
      };
    }

    const ageMs = Math.max(
      0, Date.now() - reading.recordedAt
    );

    return {
      state: ageMs > CONFIG.offlineAfterMs
        ? 'OFFLINE'
        : ageMs > CONFIG.staleAfterMs ? 'STALE' : 'FRESH',
      ageSeconds: Math.floor(ageMs / 1000),
      recordedAt: reading.recordedAt
    };
  }

  function renderStatus() {
    const stationId =
      window.App?.getState()?.activeStationId;

    const status = getStatus(stationId);

    const badge =
      document.getElementById('sensorFreshness');

    const lastUpdated =
      document.getElementById('sensorLastUpdated');

    const dataAge =
      document.getElementById('sensorDataAge');

    if (badge) {
      badge.textContent = status.state;

      const colors = {
        FRESH: '#22c55e',
        STALE: '#f59e0b',
        OFFLINE: '#f87171',
        UNAVAILABLE: '#94a3b8'
      };

      badge.style.color = colors[status.state];
    }

    if (lastUpdated) {
      lastUpdated.textContent = status.recordedAt
        ? new Date(status.recordedAt)
            .toLocaleString('en-IN', {
              timeZone: 'Asia/Kolkata'
            }) + ' IST'
        : 'No reading received';
    }

    if (dataAge) {
      dataAge.textContent =
        status.ageSeconds === null
          ? '--'
          : `${status.ageSeconds} seconds`;
    }

    const issues = document.getElementById('deviceIssues');
    if (issues) {
      const device = deviceReports.get(stationId);
      issues.textContent = !device ? 'No device report'
        : device.issues.length ? device.issues.join(', ') : 'No faults reported';
    }
  }

  window.SensorHealth = {
    recordTelemetry,
    recordDevice,
    getStatus,
    renderStatus
  };

  document.addEventListener('DOMContentLoaded', () => {
    renderStatus();

    setInterval(
      renderStatus,
      CONFIG.refreshIntervalMs
    );
  });

})();
