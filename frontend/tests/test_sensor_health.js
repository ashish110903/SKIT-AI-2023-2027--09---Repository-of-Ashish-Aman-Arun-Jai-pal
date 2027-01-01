const assert = require('assert');
const { createSensorHealthMonitor } = require('../js/sensor_health.js');

let fakeNow = Date.parse('2027-01-01T12:00:00Z');
const monitor = createSensorHealthMonitor(() => fakeNow);

// 1. Unavailable state before telemetry arrives
assert.strictEqual(monitor.getStationHealth('STN-01').state, 'unavailable');

// 2. Rejects naive timestamps without timezone
assert.strictEqual(
  monitor.recordTelemetry('STN-01', { timestamp: '2027-01-01T12:00:00', rainfall_mm: 5 }),
  false
);

// 3. Accepts valid live telemetry
assert.strictEqual(
  monitor.recordTelemetry('STN-01', { timestamp: '2027-01-01T11:59:30Z', rainfall_mm: 5 }),
  true
);
const live = monitor.getStationHealth('STN-01');
assert.strictEqual(live.state, 'live');
assert.strictEqual(live.isLive, true);
assert.ok(live.telemetry !== null);

// 4. Transitions to stale after 90s and prevents stale telemetry from appearing live
fakeNow += 120 * 1000;
const stale = monitor.getStationHealth('STN-01');
assert.strictEqual(stale.state, 'stale');
assert.strictEqual(stale.isLive, false);
assert.strictEqual(stale.telemetry, null);

// 5. Transitions to offline after 300s
fakeNow += 240 * 1000;
assert.strictEqual(monitor.getStationHealth('STN-01').state, 'offline');

// 6. Rejects out-of-order older telemetry
assert.strictEqual(
  monitor.recordTelemetry('STN-01', { timestamp: '2027-01-01T11:58:00Z', rainfall_mm: 1 }),
  false
);

console.log('Frontend sensor health tests passed (6 assertions).');
