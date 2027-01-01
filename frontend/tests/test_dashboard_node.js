// Run with:  node --test frontend/tests/test_dashboard_node.js
const test = require('node:test');
const assert = require('node:assert');
const { loadPage } = require('./page_stub.js');

const now = () => new Date().toISOString();
const reading = changes => ({
  stationId: 'STN-01', timestamp: now(), rainfallRate: 12.34, rainAccum1h: 5, pressure: 801.2, pressureDropRate: -2,
  temperature: 14.2, dewPoint: 12, humidity: 88, battery: '71%', signal: '-98 dBm', ...changes
});
const warning = { id: 7, stationId: 'STN-01', level: 'WARNING', desc: '<img src=x onerror=alert(1)>', time: now() };

function server(routes) {
  return target => {
    const key = Object.keys(routes).find(name => target.startsWith(name));
    if (!key) return { status: 404 };
    if (routes[key] instanceof Error) throw routes[key];
    return routes[key].status ? routes[key] : { body: routes[key] };
  };
}
const routes = changes => ({
  '/sensors/latest': reading(), '/sensors/history': [], '/alerts/active': [], '/alerts/7/ack': { done: true },
  '/predict/status': { probability: 41, risk_level: 'WATCH', factors: { rainSpike: 'Moderate' } },
  '/stations': [{ id: 'STN-01', device: { issues: ['BME280 not responding'] } }], ...changes
});

test('live values, risk, health and device faults reach the page', async () => {
  const page = loadPage(server(routes()));
  await page.settle();
  assert.equal(page.text('valRainfall'), '12.3');
  assert.match(page.text('nodeBattery'), /71%/);
  assert.equal(page.text('sensorFreshness'), 'FRESH');
  assert.equal(page.text('deviceIssues'), 'BME280 not responding');
  assert.match(page.text('riskLevelBadge'), /WATCH/);
  assert.equal(page.window.TelemetryCharts.getData().labels.length, 1);
  await page.window.BackendAPI.syncNow();
  assert.equal(page.window.TelemetryCharts.getData().labels.length, 1, 'the same reading is drawn once');
});

test('missing values never show as undefined or NaN', async () => {
  const page = loadPage(server(routes({ '/sensors/latest': { timestamp: now(), rainfallRate: undefined, pressure: null } })));
  await page.settle();
  for (const id of ['valRainfall', 'valRainAccum', 'valPressure', 'valTemp', 'valDewPoint', 'valHumidity']) {
    assert.equal(page.text(id), '--', id);
  }
});

test('a silent station and an unreachable backend are not shown as normal', async () => {
  const silent = loadPage(server(routes({ '/sensors/latest': { status: 404 }, '/predict/status': { probability: null, risk_level: 'UNKNOWN' } })));
  await silent.settle();
  assert.equal(silent.text('riskLevelBadge'), 'NO RECENT DATA');
  assert.match(silent.text('networkText'), /no data/);
  const down = loadPage(() => { throw new Error('refused'); });
  await down.settle();
  assert.match(down.text('networkText'), /unreachable/);
  assert.equal(down.text('riskLevelBadge'), 'NO RECENT DATA');
});

test('old readings become stale, then offline', async () => {
  const ago = seconds => new Date(Date.now() - seconds * 1000).toISOString();
  for (const [seconds, state] of [[120, 'STALE'], [600, 'OFFLINE']]) {
    const page = loadPage(server(routes({ '/sensors/latest': reading({ timestamp: ago(seconds) }) })));
    await page.settle();
    assert.equal(page.text('sensorFreshness'), state);
  }
});

test('a warning is shown once, escaped, acknowledged in the backend, and then cleared', async () => {
  const data = routes({ '/alerts/active': [warning] });
  const page = loadPage(server(data));
  await page.settle();
  assert.ok(page.element('emergencyModal').classList.contains('active'));
  await page.window.BackendAPI.syncNow();
  const log = page.element('alertsLogBody');
  assert.equal(log.children.length, 1);
  assert.equal(log.children[0].children[3]._text, warning.desc, 'stored as text, not HTML');
  await page.window.AlertsManager.acknowledgeActiveAlert();
  assert.ok(page.requests.includes('POST /alerts/7/ack'));
  assert.match(page.text('alertsLogBody'), /acknowledged by operator/);
  data['/alerts/active'] = [];
  await page.window.BackendAPI.syncNow();
  assert.ok(!page.element('emergencyBanner').classList.contains('active'));
});

test('finished alerts are listed after a refresh, without sounding the alarm', async () => {
  const past = [
    { id: 9, stationId: 'STN-02', level: 'WARNING', desc: 'newer', time: now(), acknowledged: false, resolvedAt: now() },
    { id: 8, stationId: 'STN-01', level: 'WATCH', desc: 'older', time: now(), acknowledged: true, resolvedAt: null },
    { id: 7, stationId: 'STN-01', level: 'WARNING', desc: 'still active', time: now(), acknowledged: false, resolvedAt: null }
  ];
  const page = loadPage(server(routes({ '/alerts/history': past })));
  await page.settle();
  const rows = page.element('alertsLogBody').children.map(row => `${row.children[3]._text} ${row.children[4]._text}`);
  assert.deepEqual(rows, ['newer Ended', 'older Acknowledged']);
  assert.ok(!page.element('emergencyModal').classList.contains('active'));
  await page.window.BackendAPI.syncNow();
  assert.equal(page.element('alertsLogBody').children.length, 2);
});

test('hourly rain separates "no data" from "no rain"', async () => {
  const hour = Math.floor(Date.now() / 3600000) * 3600000;
  const rows = [{ hour: new Date(hour - 3600000).toISOString(), rain_mm: 0 }, { hour: new Date(hour).toISOString(), rain_mm: 4.25 }];
  const page = loadPage(server(routes({ '/sensors/summary': rows })));
  await page.settle();
  assert.equal(page.text('rainHistoryTotal'), '4.3 mm');
  assert.match(page.text('rainHistoryNote'), /2 of 24 hours/);
  const filled = page.window.RainHistory.fillHours(rows);
  assert.deepEqual([filled.length, filled[21].rain, filled[22].rain, filled[23].rain], [24, null, 0, 4.25]);
  assert.match(page.element('btnExportCsv').href, /export\.csv\?station_id=STN-01$/);
  const failed = loadPage(server(routes()));
  await failed.settle();
  assert.match(failed.text('rainHistoryNote'), /could not be loaded/);
});

test('the rain gauge calibration state is shown', async () => {
  const station = { id: 'STN-01', mm_per_tip: 0.2794, calibrated: false };
  const page = loadPage(server(routes({ '/stations': [station] })));
  await page.settle();
  assert.match(page.text('metaCalibration'), /0\.2794 .*not calibrated/);
});

test('simulation is labelled and live updates do not mix with it', async () => {
  const page = loadPage(server(routes()));
  await page.settle();
  page.window.SimulationEngine.triggerCloudburst();
  assert.equal(page.element('simulationNotice').hidden, false);
  await page.window.BackendAPI.syncNow();
  assert.equal(page.text('valRainfall'), '88.5');
  page.window.SimulationEngine.returnToLive();
  await page.settle();
  assert.equal(page.text('valRainfall'), '12.3');
  assert.ok(!page.element('emergencyBanner').classList.contains('active'));
});

test("the dashboard's own test suite passes", async () => {
  const page = loadPage(server(routes()));
  await page.settle();
  const result = page.window.DashboardTester.runAll();
  assert.equal(result.passed, result.total, page.text('testResultsList'));
});
