/**
 * Cloudburst Early Warning & Alarm System - AI/ML Risk Gauge Component
 * Sprint 3: Display the prediction result (show detected risk on dashboard)
 * Author: Jai Pal (Frontend Lead)
 */

(function () {
  'use strict';

  // SVG Gauge Arc Circumference: 283 px (half-circle r=90)
  const MAX_STROKE_OFFSET = 283;

  /**
   * Update the Risk Assessment Display based on ML Output
   * @param {number} probability - Cloudburst probability percentage (0 to 100)
   * @param {Object} factors - Precursor atmospheric anomaly indicators
   * @param {string} riskLevel - Level decided by the backend; worked out from the index when omitted
   */
  function updateRisk(probability, factors, riskLevel) {
    const unknown = riskLevel === 'UNKNOWN' || probability === null || probability === undefined || !Number.isFinite(Number(probability));
    const clampedProb = unknown ? 0 : Math.max(0, Math.min(100, Number(probability)));
    const tier = unknown ? 'UNKNOWN' : riskLevel || (clampedProb >= 75 ? 'WARNING' : clampedProb >= 35 ? 'WATCH' : 'NORMAL');

    // Calculate stroke offset
    // 0% -> 283 (empty), 100% -> 0 (full arc)
    const offset = MAX_STROKE_OFFSET - (clampedProb / 100) * MAX_STROKE_OFFSET;

    const arc = document.getElementById('gaugeArc');
    const probText = document.getElementById('riskPercentage');
    const badge = document.getElementById('riskLevelBadge');

    if (arc) {
      arc.style.strokeDashoffset = offset;
    }

    if (probText) {
      probText.textContent = unknown ? '--' : clampedProb.toFixed(1);
    }

    // Determine Risk Level Tier
    let level = 'NORMAL';
    let badgeClass = 'risk-badge normal';
    let strokeColor = 'var(--status-normal)';

    if (tier === 'UNKNOWN') {
      level = 'NO RECENT DATA';
      badgeClass = 'risk-badge unknown';
      strokeColor = '#64748b';
    } else if (tier === 'WARNING') {
      level = 'LEVEL 2: CLOUDBURST WARNING';
      badgeClass = 'risk-badge warning';
      strokeColor = 'var(--status-warning)';
    } else if (tier === 'WATCH') {
      level = 'LEVEL 1: ELEVATED WATCH';
      badgeClass = 'risk-badge watch';
      strokeColor = 'var(--status-watch)';
    } else {
      level = 'LEVEL 0: NORMAL';
      badgeClass = 'risk-badge normal';
      strokeColor = 'var(--status-normal)';
    }

    if (arc) arc.style.stroke = strokeColor;
    if (badge) {
      badge.className = badgeClass;
      badge.textContent = level;
    }

    // Update Anomaly Checklist Factors
    const shown = unknown ? {} : factors || {};
    const color = tier === 'WARNING' ? 'var(--color-rose)' : 'var(--text-main)';
    [['factorPressure', shown.pressureDrop], ['factorRain', shown.rainSpike], ['factorMoisture', shown.moisture]]
      .forEach(([id, value]) => {
        const element = document.getElementById(id);
        if (!element) return;
        element.textContent = value || '--';
        element.style.color = color;
      });
    // Alerts come from the backend alert list, so the gauge never starts the siren itself.
  }

  window.RiskGauge = {
    updateRisk
  };

  document.addEventListener('DOMContentLoaded', () => {
    updateRisk(null);
  });
})();
