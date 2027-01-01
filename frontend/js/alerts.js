/**
 * Cloudburst Early Warning & Alarm System - Emergency Alerts & Siren Synthesizer
 * Sprint 4: Display warning notification (create interface for showing emergency)
 * Author: Jai Pal (Frontend Lead)
 */

(function () {
  'use strict';

  // Audio Context & Siren State
  let audioCtx = null;
  let sirenOscillator = null;
  let sirenGain = null;
  let sirenInterval = null;
  let isSirenPlaying = false;
  let isAudioEnabled = true;

  // Active Alert Tracking
  let currentActiveAlert = null;
  const shownAlerts = new Set();

  /**
   * Initialize Web Audio API Synthesizer for Emergency Warning Siren
   */
  function initAudioContext() {
    if (!audioCtx) {
      const AudioContextClass = window.AudioContext || window.webkitAudioContext;
      if (AudioContextClass) {
        audioCtx = new AudioContextClass();
      }
    }
    if (audioCtx && audioCtx.state === 'suspended') {
      audioCtx.resume();
    }
  }

  /**
   * Start Emergency Alarm Siren (Pulsating two-tone emergency pitch)
   */
  function startSiren() {
    if (!isAudioEnabled) return;
    initAudioContext();
    if (!audioCtx || isSirenPlaying) return;

    try {
      sirenOscillator = audioCtx.createOscillator();
      sirenGain = audioCtx.createGain();

      sirenOscillator.type = 'sawtooth';
      sirenOscillator.frequency.setValueAtTime(650, audioCtx.currentTime);

      sirenGain.gain.setValueAtTime(0.15, audioCtx.currentTime); // controlled volume

      sirenOscillator.connect(sirenGain);
      sirenGain.connect(audioCtx.destination);

      sirenOscillator.start();
      isSirenPlaying = true;

      // Two-tone frequency modulation (650 Hz to 950 Hz sweep)
      let highTone = false;
      sirenInterval = setInterval(() => {
        if (!isSirenPlaying || !audioCtx) return;
        const targetFreq = highTone ? 650 : 950;
        sirenOscillator.frequency.exponentialRampToValueAtTime(targetFreq, audioCtx.currentTime + 0.35);
        highTone = !highTone;
      }, 400);

      updateAudioButtonUI(true);
    } catch (e) {
      console.warn('Audio synthesis not permitted without initial user interaction:', e);
    }
  }

  /**
   * Stop Emergency Alarm Siren
   */
  function stopSiren() {
    if (sirenInterval) {
      clearInterval(sirenInterval);
      sirenInterval = null;
    }
    if (sirenOscillator) {
      try {
        sirenOscillator.stop();
        sirenOscillator.disconnect();
      } catch (e) {}
      sirenOscillator = null;
    }
    isSirenPlaying = false;
    updateAudioButtonUI(false);
  }

  /**
   * Toggle Audio Siren Enabled/Muted state
   */
  function toggleAudio() {
    initAudioContext();
    isAudioEnabled = !isAudioEnabled;
    if (!isAudioEnabled && isSirenPlaying) {
      stopSiren();
    }
    updateAudioButtonUI(isSirenPlaying);
  }

  function updateAudioButtonUI(playing) {
    const icon = document.getElementById('audioIcon');
    const label = document.getElementById('audioLabel');
    if (!icon || !label) return;

    if (!isAudioEnabled) {
      icon.textContent = '🔇';
      label.textContent = 'Siren Muted';
    } else if (playing) {
      icon.textContent = '🔊';
      label.textContent = 'ALARM SOUNDING';
    } else {
      icon.textContent = '🔈';
      label.textContent = 'Siren Armed';
    }
  }

  /**
   * Show backend alerts once each, and clear the banner when none is active
   */
  function syncAlerts(alerts) {
    alerts.filter(a => !shownAlerts.has(a.id)).reverse().forEach(a => {
      shownAlerts.add(a.id);
      if (a.level === 'WARNING') {
        triggerWarningAlert(a);
      } else {
        logAlertEvent({ time: alertTime(a), station: a.stationId, level: a.level, desc: a.desc, status: 'Active' });
      }
    });
    if (!alerts.some(a => a.level === 'WARNING')) {
      document.getElementById('emergencyModal')?.classList.remove('active');
      currentActiveAlert = null;
      dismissWarningAlert();
    }
  }

  function alertTime(alert) {
    return (alert.time ? new Date(alert.time) : new Date())
      .toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata' }) + ' IST';
  }

  /**
   * Display Emergency Warning Alert (Banner, Modal & Audio)
   */
  function triggerWarningAlert(alert) {
    currentActiveAlert = alert;

    // 1. Show Top Emergency Banner
    const banner = document.getElementById('emergencyBanner');
    const bannerStation = document.getElementById('bannerStation');
    if (banner) banner.classList.add('active');
    if (bannerStation) bannerStation.textContent = alert.stationId || 'Unknown station';

    // 2. Open Emergency Modal
    const modal = document.getElementById('emergencyModal');
    const title = document.getElementById('modalAlertTitle');
    const desc = document.getElementById('modalAlertDesc');
    const time = document.getElementById('modalAlertTime');
    const stn = document.getElementById('modalAlertStation');

    if (modal) modal.classList.add('active');
    if (title) title.textContent = `CLOUDBURST ${alert.level} ACTIVATED`;
    if (desc) desc.textContent = alert.desc;
    if (time) time.textContent = alertTime(alert);
    if (stn) stn.textContent = alert.stationId || 'Unknown station';

    // 3. Sound Alarm
    startSiren();

    // 4. Append to Alert Dispatch Log
    logAlertEvent({
      time: alertTime(alert),
      station: alert.stationId || 'Unknown station',
      level: alert.level,
      desc: alert.desc,
      status: 'Active Warning'
    });
  }

  /**
   * Dismiss Warning UI once condition clears
   */
  function dismissWarningAlert() {
    const banner = document.getElementById('emergencyBanner');
    if (banner) banner.classList.remove('active');
    stopSiren();
  }

  /**
   * Acknowledge Active Alert by Operator
   */
  async function acknowledgeActiveAlert() {
    const alert = currentActiveAlert;
    currentActiveAlert = null;
    document.getElementById('emergencyModal')?.classList.remove('active');
    stopSiren();
    if (!alert) return;

    // Simulated alerts have no backend ID.
    const saved = alert.id === undefined || await window.BackendAPI.acknowledgeAlert(alert.id);
    logAlertEvent({
      time: alertTime({}),
      station: alert.stationId || 'Unknown station',
      level: 'ACK',
      desc: saved ? 'Alert acknowledged by operator.' : 'Alert silenced here, but the backend could not be told. Try again.',
      status: saved ? 'Acknowledged' : 'Not saved'
    });
    if (!saved) shownAlerts.delete(alert.id);
  }

  /**
   * Append an event to the Early Warning Notification Log table
   */
  function logAlertEvent(entry, atEnd = false) {
    const tableBody = document.getElementById('alertsLogBody');
    if (!tableBody) return;

    const tr = document.createElement('tr');
    let badgeClass = 'trend-stable';
    if (entry.level === 'WARNING') badgeClass = 'trend-up';
    else if (entry.level === 'WATCH') badgeClass = 'trend-down';

    // textContent, because station names and descriptions come from outside the page
    [entry.time, entry.station, entry.level, entry.desc, entry.status].forEach((value, i) => {
      const td = document.createElement('td');
      const target = i === 2 ? document.createElement('span') : td;
      if (i === 2) {
        target.className = `kpi-badge ${badgeClass}`;
        td.appendChild(target);
      }
      target.textContent = value;
      tr.appendChild(td);
    });

    if (atEnd) {
      if (tableBody.children.length < 10) tableBody.appendChild(tr);
      return;
    }

    // Keep log clean (last 10 events)
    if (tableBody.children.length >= 10) {
      tableBody.removeChild(tableBody.lastElementChild);
    }
    tableBody.insertBefore(tr, tableBody.firstChild);
  }

  /**
   * Fill the log with finished alerts after the page is opened. Active alerts are shown by syncAlerts.
   */
  function showPastAlerts(alerts) {
    alerts.filter(a => (a.acknowledged || a.resolvedAt) && !shownAlerts.has(a.id)).forEach(a => {
      shownAlerts.add(a.id);
      const time = new Date(a.time).toLocaleString('en-IN', {
        timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit'
      });
      logAlertEvent({
        time: `${time} IST`, station: a.stationId, level: a.level, desc: a.desc,
        status: a.acknowledged ? 'Acknowledged' : 'Ended'
      }, true);
    });
  }

  function clearAcks() {
    const tableBody = document.getElementById('alertsLogBody');
    if (tableBody) tableBody.innerHTML = '';
  }

  // Bind Buttons
  document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('btnAudioToggle')?.addEventListener('click', toggleAudio);
    document.getElementById('btnBannerMute')?.addEventListener('click', stopSiren);
  });

  window.AlertsManager = {
    syncAlerts,
    showPastAlerts,
    triggerWarningAlert,
    dismissWarningAlert,
    acknowledgeActiveAlert,
    muteSiren: stopSiren,
    startSiren,
    toggleAudio,
    logAlertEvent,
    clearAcks
  };
})();
