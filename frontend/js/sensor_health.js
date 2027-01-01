/**
 * Cloudburst Early Warning & Alarm System
 * Station-wise Sensor Health & Data Freshness Monitoring
 * Module: Frontend
 */
(function (root) {
  'use strict';

  const CONFIG = {
    staleAfterMs: 90000,
    offlineAfterMs: 300000,
    futureToleranceMs: 5000,
  };

  function classifyFreshness(recordedAtMs, nowMs) {
    if (!Number.isFinite(recordedAtMs)) return 'unavailable';
    const ageMs = nowMs - recordedAtMs;
    if (ageMs < -CONFIG.futureToleranceMs) return 'unavailable';
    if (ageMs <= CONFIG.staleAfterMs) return 'live';
    if (ageMs <= CONFIG.offlineAfterMs) return 'stale';
    return 'offline';
  }

  function createSensorHealthMonitor(nowFn) {
    const getNow = typeof nowFn === 'function' ? nowFn : () => Date.now();
    const stations = new Map();

    function recordTelemetry(stationId, telemetry) {
      if (!stationId || !telemetry || typeof telemetry.timestamp !== 'string') {
        return false;
      }
      if (!/(Z|[+-]\d{2}:\d{2})$/i.test(telemetry.timestamp)) {
        return false;
      }
      const recordedAt = Date.parse(telemetry.timestamp);
      const now = getNow();
      if (!Number.isFinite(recordedAt) || recordedAt > now + CONFIG.futureToleranceMs) {
        return false;
      }
      const prev = stations.get(stationId);
      if (prev && recordedAt < prev.recordedAt) {
        return false;
      }
      stations.set(stationId, {
        stationId,
        recordedAt,
        receivedAt: now,
        telemetry,
      });
      return true;
    }

    function getStationHealth(stationId) {
      const entry = stations.get(stationId);
      if (!entry) {
        return { stationId, state: 'unavailable', isLive: false, lastUpdated: null };
      }
      const state = classifyFreshness(entry.recordedAt, getNow());
      return {
        stationId,
        state,
        isLive: state === 'live',
        lastUpdated: new Date(entry.recordedAt).toISOString(),
        telemetry: state === 'live' ? entry.telemetry : null,
      };
    }

    function listStationHealth() {
      return Array.from(stations.keys()).map(getStationHealth);
    }

    return {
      CONFIG,
      classifyFreshness,
      recordTelemetry,
      getStationHealth,
      listStationHealth,
    };
  }

  const api = { CONFIG, classifyFreshness, createSensorHealthMonitor };
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  } else {
    root.SensorHealth = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : window);
