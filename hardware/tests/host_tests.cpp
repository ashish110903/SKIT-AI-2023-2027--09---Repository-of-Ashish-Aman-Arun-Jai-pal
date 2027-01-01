// PC tests for hardware/firmware/node_logic.h. They do not test real hardware.
#include <math.h>

#include <string>

#include "../firmware/node_logic.h"

static int failures = 0;
#define CHECK(x) do { if (!(x)) { ++failures; printf("FAIL line %d: %s\n", __LINE__, #x); } } while (0)

static std::string ack(const char *body) {
  char out[80];
  finishFrame(out, sizeof out, body);
  return out;
}

static void frames() {
  char out[128];
  Measurement ok = {true, 6502, -35, 905};
  CHECK(buildUplink(out, sizeof out, "STN-02", 7, 90, 12, ok, 3900, 0) > 0);
  CHECK(std::string(out).rfind("$CB,1,STN-02,7,90,12,6502,-35,905,3900,0*", 0) == 0);
  Measurement bad = {false, 0, 0, 0};
  buildUplink(out, sizeof out, "STN-02", 8, 120, 12, bad, -1, FLAG_BME_FAIL);
  CHECK(std::string(out).find(",NA,NA,NA,NA,1*") != std::string::npos);
  CHECK(buildUplink(out, 10, "STN-02", 8, 120, 12, ok, 3900, 0) == 0);

  bool alarm = false;
  std::string good = ack("AK,1,STN-02,7,1");
  CHECK(parseAck(good.c_str(), "STN-02", 7, &alarm) && alarm);
  CHECK(!parseAck(good.c_str(), "STN-02", 8, &alarm));
  CHECK(!parseAck(good.c_str(), "STN-03", 7, &alarm));
  CHECK(!parseAck(ack("AK,1,STN-02,7,2").c_str(), "STN-02", 7, &alarm));
  good[5] = '2';
  CHECK(!parseAck(good.c_str(), "STN-02", 7, &alarm));
  CHECK(!parseAck("", "STN-02", 7, &alarm));
  CHECK(!parseAck(std::string(200, '$').c_str(), "STN-02", 7, &alarm));
}

static void linkRecovery() {
  LinkManager link;
  uint32_t now = 0xFFFFF000u;  // close to the millis() rollover
  link.queue();
  int sent = 0, restarts = 0;
  uint32_t previous = now, lastGap = 0;
  for (int i = 0; i < 400000 && restarts < 4; i += 100, now += 100) {
    LinkManager::Action action = link.poll(now);
    if (action == LinkManager::TRANSMIT) ++sent;
    if (action == LinkManager::RESTART_RADIO) {
      ++restarts;
      // The first gap also holds three send attempts, so compare from the second one.
      if (restarts > 1) {
        CHECK(now - previous > lastGap);
        lastGap = now - previous;
      }
      previous = now;
      link.radioRestarted(false, now);
    }
  }
  CHECK(sent == 3);
  CHECK(restarts == 4);
  CHECK(!link.healthy());
  LinkManager again;
  again.queue();
  for (uint32_t t = 0; t < 60000; t += 100) {
    if (again.poll(t) == LinkManager::RESTART_RADIO) { again.radioRestarted(true, t); break; }
  }
  CHECK(again.idle());
  again.queue();
  CHECK(again.sequence() == 2);
  CHECK(again.poll(70000) == LinkManager::TRANSMIT);
  again.acknowledged();
  CHECK(again.healthy());
  CHECK(again.takeRecovered());
  CHECK(!again.takeRecovered());
}

static void trends() {
  TrendTracker t;
  for (int i = 0; i <= 60; ++i) t.add(i, true, 800.0f - i * 0.1f);
  CHECK(fabsf(t.rainRate(0.2794f) - 15 * 0.2794f * 4) < 0.01f);
  CHECK(fabsf(t.pressureRate() + 6.0f) < 0.05f);
  t.add(61, false, 0);
  CHECK(t.pressureRate() == 0.0f);
  TrendTracker fresh;
  fresh.add(0, true, 800);
  fresh.add(2, true, 790);
  CHECK(fresh.pressureRate() == 0.0f);
  CHECK(!localWarning(fresh.rainRate(0.2794f), fresh.pressureRate()));
  CHECK(localWarning(120, 0) && localWarning(60, -4) && !localWarning(60, -1));
  CHECK(fabsf(calibratedMmPerTip(200, 100, 72) - 0.2778f) < 0.001f);
  CHECK(calibratedMmPerTip(200, 100, 0) == 0.0f);
}

static void calibrationAndConsole() {
  CalibrationSession c;
  CHECK(c.rainTips(5) == 5);
  c.start(5, 1000);
  CHECK(c.active() && c.rainTips(40) == 5);
  CHECK(!c.expired(1000 + CalibrationSession::TIMEOUT_MS - 1) && c.expired(1000 + CalibrationSession::TIMEOUT_MS));
  CHECK(c.stop(77) == 72 && c.rainTips(77) == 5 && c.rainTips(80) == 8);
  CHECK(c.stop(90) == 0);
  c.start(80, 0);
  CHECK(c.stop(90) == 10 && c.rainTips(91) == 9);
  CHECK(!validMmPerTip(NAN) && !validMmPerTip(27.9f) && validMmPerTip(0.2794f));

  CHECK(parseCommand("").type == CMD_EMPTY && parseCommand(" diag").type == CMD_DIAG);
  CHECK(parseCommand("cal start").type == CMD_CAL_START);
  Command stop = parseCommand("cal stop 200 100.5");
  CHECK(stop.type == CMD_CAL_STOP && stop.a == 200 && stop.b == 100.5f);
  for (const char *bad : {"cal stop 200", "cal stop -1 100", "cal stop 200 100 5", "set mmtip 27.9", "set mmtip nan", "x"})
    CHECK(parseCommand(bad).type == CMD_BAD);
  CHECK(parseCommand("set mmtip 0.2").type == CMD_SET_MM);
}

static void frozenSensor() {
  StuckDetector s;
  Measurement m = {true, 8000, 145, 800};
  for (int i = 0; i < 60; ++i) s.add(m);
  CHECK(!s.stuck());
  s.add(m);
  CHECK(s.stuck());
  m.pressureX10 = 8001;
  s.add(m);
  CHECK(!s.stuck());
  Measurement failed = {false, 0, 0, 0};
  for (int i = 0; i < 100; ++i) s.add(failed);
  CHECK(!s.stuck());  // a dead sensor has its own flag
}

static void compensation() {
  // Worked example from the Bosch BMP280 datasheet, which uses the same T and P formulas.
  Bme280Calibration c = {27504, 26435, -1000, 36477, -10685, 3024, 2855, 140, -7, 15500, -14600, 6000,
                         75, 362, 0, 313, 50, 30};
  int32_t fine = bmeFineTemperature(c, 519888);
  CHECK(fabsf(bmeTemperatureC(fine) - 25.08f) < 0.01f);
  CHECK(fabsf(bmePressureHpa(c, fine, 415148) - 1006.53f) < 0.02f);
  float h = bmeHumidityPct(c, fine, 30000);
  CHECK(h > 0.0f && h < 100.0f);
  CHECK(bmeHumidityPct(c, fine, 65535) == 100.0f);
  CHECK(!plausible(0, 20, 50) && plausible(650, 5, 90));
}

int main() {
  frames();
  linkRecovery();
  trends();
  calibrationAndConsole();
  frozenSensor();
  compensation();
  printf(failures ? "%d check(s) failed\n" : "All host checks passed\n", failures);
  return failures != 0;
}
