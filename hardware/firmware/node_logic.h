// Node logic with no Arduino calls, so the same code is tested on a PC
// (hardware/tests/host_tests.cpp) and compiled into the ESP32 firmware.
#ifndef NODE_LOGIC_H
#define NODE_LOGIC_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum NodeFlags : uint8_t {
  FLAG_BME_FAIL = 0x01,
  FLAG_LORA_RECOVERED = 0x02,
  FLAG_LOW_BATTERY = 0x04,
  FLAG_ALARM_ACTIVE = 0x08,
  FLAG_BME_STUCK = 0x10,
  FLAG_CALIBRATING = 0x20,
  FLAG_RESET_AFTER_HANG = 0x40,
};

struct Measurement {
  bool valid;
  int32_t pressureX10;  // hPa x 10
  int32_t tempX10;      // C x 10
  int32_t humidityX10;  // % x 10
};

// ---------------------------------------------------------------- frames
inline uint8_t xorChecksum(const char *text, size_t length) {
  uint8_t value = 0;
  for (size_t i = 0; i < length; ++i) value ^= static_cast<uint8_t>(text[i]);
  return value;
}

// Writes "$<body>*<CS>". Returns the length, or 0 when it does not fit.
inline size_t finishFrame(char *out, size_t size, const char *body) {
  int n = snprintf(out, size, "$%s*%02X", body, xorChecksum(body, strlen(body)));
  return (n > 0 && static_cast<size_t>(n) < size) ? static_cast<size_t>(n) : 0;
}

// batteryMv < 0 means "not measured". Failed sensor values are sent as NA.
inline size_t buildUplink(char *out, size_t size, const char *station, uint16_t seq, uint32_t uptimeS,
                          uint32_t tipsTotal, const Measurement &m, int32_t batteryMv, uint8_t flags) {
  char env[40], battery[12], body[112];
  if (m.valid) {
    snprintf(env, sizeof env, "%ld,%ld,%ld", (long)m.pressureX10, (long)m.tempX10, (long)m.humidityX10);
  } else {
    snprintf(env, sizeof env, "NA,NA,NA");
  }
  if (batteryMv >= 0) snprintf(battery, sizeof battery, "%ld", (long)batteryMv);
  else snprintf(battery, sizeof battery, "NA");
  int n = snprintf(body, sizeof body, "CB,1,%s,%u,%lu,%lu,%s,%s,%X", station, seq, (unsigned long)uptimeS,
                   (unsigned long)tipsTotal, env, battery, flags);
  if (n <= 0 || static_cast<size_t>(n) >= sizeof body) return 0;
  return finishFrame(out, size, body);
}

// True only for an undamaged acknowledgement of this station and sequence number.
inline bool parseAck(const char *frame, const char *station, uint16_t seq, bool *alarm) {
  size_t length = strlen(frame);
  while (length && (frame[length - 1] == '\n' || frame[length - 1] == '\r')) --length;
  if (length < 8 || length > 64 || frame[0] != '$' || frame[length - 3] != '*') return false;
  char body[64], expected[4];
  memcpy(body, frame + 1, length - 4);
  body[length - 4] = 0;
  snprintf(expected, sizeof expected, "%02X", xorChecksum(body, length - 4));
  if (strncmp(frame + length - 2, expected, 2) != 0) return false;
  char start[40];
  int n = snprintf(start, sizeof start, "AK,1,%s,%u,", station, seq);
  if (n <= 0 || static_cast<size_t>(n) >= sizeof start || strncmp(body, start, n) != 0) return false;
  const char *value = body + n;
  if ((value[0] != '0' && value[0] != '1') || value[1] != 0) return false;
  *alarm = value[0] == '1';
  return true;
}

// ---------------------------------------------------------------- radio link
// Sends one packet at a time. After MAX_ATTEMPTS without an acknowledgement the radio is
// restarted, with a growing pause. All time checks survive the 49-day millis() rollover.
class LinkManager {
 public:
  enum Action { NONE, TRANSMIT, RESTART_RADIO };
  static const uint8_t MAX_ATTEMPTS = 3;
  static const uint32_t ACK_TIMEOUT_MS = 3000;
  static const uint32_t FIRST_BACKOFF_MS = 5000;
  static const uint32_t MAX_BACKOFF_MS = 300000;

  bool idle() const { return state_ == IDLE; }
  bool healthy() const { return failures_ == 0; }
  uint16_t sequence() const { return sequence_; }
  uint32_t failures() const { return failures_; }

  void queue() {
    if (state_ != IDLE) return;
    ++sequence_;
    attempts_ = 0;
    state_ = READY;
  }

  Action poll(uint32_t now) {
    if (state_ == READY) {
      ++attempts_;
      since_ = now;
      state_ = WAITING;
      return TRANSMIT;
    }
    if (state_ == WAITING && now - since_ >= ACK_TIMEOUT_MS) {
      if (attempts_ < MAX_ATTEMPTS) {
        state_ = READY;
        return NONE;
      }
      enterBackoff(now);
      return NONE;
    }
    if (state_ == BACKOFF && now - since_ >= backoff_) {
      state_ = RESTARTING;
      return RESTART_RADIO;
    }
    return NONE;
  }

  void radioRestarted(bool ok, uint32_t now) {
    if (ok) state_ = IDLE;
    else enterBackoff(now);
  }

  void acknowledged() {
    if (state_ != WAITING) return;
    recovered_ = recovered_ || failures_ > 0;
    failures_ = 0;
    state_ = IDLE;
  }

  // Reports a recovery once, in the next packet.
  bool takeRecovered() {
    bool value = recovered_;
    recovered_ = false;
    return value;
  }

 private:
  enum State { IDLE, READY, WAITING, BACKOFF, RESTARTING };
  void enterBackoff(uint32_t now) {
    if (failures_ < 16) ++failures_;
    backoff_ = FIRST_BACKOFF_MS;
    for (uint32_t i = 1; i < failures_ && backoff_ < MAX_BACKOFF_MS; ++i) backoff_ *= 2;
    if (backoff_ > MAX_BACKOFF_MS) backoff_ = MAX_BACKOFF_MS;
    since_ = now;
    state_ = BACKOFF;
  }

  State state_ = IDLE;
  uint16_t sequence_ = 0;
  uint8_t attempts_ = 0;
  uint32_t failures_ = 0, since_ = 0, backoff_ = 0;
  bool recovered_ = false;
};

// ---------------------------------------------------------------- weather trend
// One sample per minute for the last hour.
class TrendTracker {
 public:
  void add(uint32_t tipsTotal, bool pressureValid, float pressureHpa) {
    head_ = (head_ + 1) % SIZE;
    tips_[head_] = tipsTotal;
    pressure_[head_] = pressureValid ? pressureHpa : 0.0f;
    if (count_ < SIZE) ++count_;
  }

  // mm/h over the last 15 minutes. Always divided by the full window.
  float rainRate(float mmPerTip) const {
    if (count_ < 2) return 0.0f;
    int back = count_ - 1 < 15 ? count_ - 1 : 15;
    return (tips_[head_] - tips_[at(back)]) * mmPerTip * 4.0f;
  }

  // hPa/h; negative is falling. 0 until 15 minutes of valid samples exist.
  float pressureRate() const {
    if (count_ == 0 || pressure_[head_] == 0.0f) return 0.0f;
    for (int back = count_ - 1; back >= 15; --back) {
      float old = pressure_[at(back)];
      if (old != 0.0f) return (pressure_[head_] - old) * 60.0f / back;
    }
    return 0.0f;
  }

 private:
  static const int SIZE = 61;
  int at(int back) const { return (head_ - back + SIZE) % SIZE; }
  uint32_t tips_[SIZE] = {};
  float pressure_[SIZE] = {};
  int head_ = SIZE - 1, count_ = 0;
};

// Same limits as backend/config.py, so the siren also works with no radio link.
inline bool localWarning(float rainMmPerHour, float pressureHpaPerHour) {
  return rainMmPerHour >= 100.0f || (rainMmPerHour >= 50.0f && pressureHpaPerHour <= -3.5f);
}

// mm per tip from a bench test: pour a measured volume through the gauge and count tips.
inline float calibratedMmPerTip(float waterMl, float funnelAreaCm2, uint32_t tips) {
  if (tips == 0 || funnelAreaCm2 <= 0.0f || waterMl <= 0.0f) return 0.0f;
  return waterMl * 10.0f / funnelAreaCm2 / tips;
}

inline bool validMmPerTip(float value) { return value >= 0.05f && value <= 2.0f; }  // also false for NaN

// Water poured in during a calibration must not count as rain, or it would raise a false alarm.
class CalibrationSession {
 public:
  static const uint32_t TIMEOUT_MS = 3600000;
  bool active() const { return active_; }
  void start(uint32_t rawTips, uint32_t now) {
    if (active_) return;
    active_ = true;
    startTips_ = rawTips;
    startedAt_ = now;
  }
  // Returns the tips counted during the session.
  uint32_t stop(uint32_t rawTips) {
    if (!active_) return 0;
    active_ = false;
    uint32_t tips = rawTips - startTips_;
    ignored_ += tips;
    return tips;
  }
  // A forgotten session ends by itself, so rain is counted again.
  bool expired(uint32_t now) const { return active_ && now - startedAt_ >= TIMEOUT_MS; }
  uint32_t rainTips(uint32_t rawTips) const { return (active_ ? startTips_ : rawTips) - ignored_; }

 private:
  bool active_ = false;
  uint32_t startTips_ = 0, startedAt_ = 0, ignored_ = 0;
};

// Real air always changes a little. Identical values for an hour mean a frozen sensor.
class StuckDetector {
 public:
  static const int LIMIT = 60;  // samples, one per minute
  void add(const Measurement &m) {
    bool same = m.valid && last_.valid && m.pressureX10 == last_.pressureX10 && m.tempX10 == last_.tempX10 &&
                m.humidityX10 == last_.humidityX10;
    count_ = same ? (count_ < LIMIT ? count_ + 1 : LIMIT) : 0;
    last_ = m;
  }
  bool stuck() const { return count_ >= LIMIT; }

 private:
  Measurement last_ = {false, 0, 0, 0};
  int count_ = 0;
};

// ---------------------------------------------------------------- USB console
enum CommandType { CMD_EMPTY, CMD_DIAG, CMD_CAL_START, CMD_CAL_STOP, CMD_SET_MM, CMD_BAD };
struct Command {
  CommandType type;
  float a, b;
};

// "diag", "cal start", "cal stop <water ml> <funnel cm2>", "set mmtip <value>"
inline Command parseCommand(const char *line) {
  Command c = {CMD_BAD, 0, 0};
  char extra;
  while (*line == ' ') ++line;
  if (*line == 0) c.type = CMD_EMPTY;
  else if (strcmp(line, "diag") == 0) c.type = CMD_DIAG;
  else if (strcmp(line, "cal start") == 0) c.type = CMD_CAL_START;
  else if (sscanf(line, "cal stop %f %f %c", &c.a, &c.b, &extra) == 2 && c.a > 0 && c.b > 0) c.type = CMD_CAL_STOP;
  else if (sscanf(line, "set mmtip %f %c", &c.a, &extra) == 1 && validMmPerTip(c.a)) c.type = CMD_SET_MM;
  return c;
}

// ---------------------------------------------------------------- BME280 maths
struct Bme280Calibration {
  uint16_t t1; int16_t t2, t3;
  uint16_t p1; int16_t p2, p3, p4, p5, p6, p7, p8, p9;
  uint8_t h1; int16_t h2; uint8_t h3; int16_t h4, h5; int8_t h6;
};

// Bosch fixed-point compensation formulas from the BME280 datasheet.
inline int32_t bmeFineTemperature(const Bme280Calibration &c, int32_t adc) {
  int32_t a = ((((adc >> 3) - ((int32_t)c.t1 << 1))) * (int32_t)c.t2) >> 11;
  int32_t d = (adc >> 4) - (int32_t)c.t1;
  return a + ((((d * d) >> 12) * (int32_t)c.t3) >> 14);
}
inline float bmeTemperatureC(int32_t fine) { return ((fine * 5 + 128) >> 8) / 100.0f; }
inline float bmePressureHpa(const Bme280Calibration &c, int32_t fine, int32_t adc) {
  int64_t a = (int64_t)fine - 128000;
  int64_t b = a * a * (int64_t)c.p6 + a * (int64_t)c.p5 * 131072 + (int64_t)c.p4 * 34359738368LL;
  a = ((a * a * (int64_t)c.p3) >> 8) + a * (int64_t)c.p2 * 4096;
  a = ((((int64_t)1 << 47) + a) * (int64_t)c.p1) >> 33;
  if (a == 0) return 0.0f;
  int64_t p = 1048576 - adc;
  p = ((p * 2147483648LL - b) * 3125) / a;
  int64_t x = ((int64_t)c.p9 * (p >> 13) * (p >> 13)) >> 25;
  int64_t y = ((int64_t)c.p8 * p) >> 19;
  p = ((p + x + y) >> 8) + (int64_t)c.p7 * 16;
  return p / 25600.0f;
}
inline float bmeHumidityPct(const Bme280Calibration &c, int32_t fine, int32_t adc) {
  float v = fine - 76800.0f;
  v = (adc - (c.h4 * 64.0f + c.h5 / 16384.0f * v)) *
      (c.h2 / 65536.0f * (1.0f + c.h6 / 67108864.0f * v * (1.0f + c.h3 / 67108864.0f * v)));
  v *= 1.0f - c.h1 * v / 524288.0f;
  return v < 0.0f ? 0.0f : (v > 100.0f ? 100.0f : v);
}

inline bool plausible(float pressureHpa, float tempC, float humidityPct) {
  return pressureHpa >= 300.0f && pressureHpa <= 1100.0f && tempC >= -40.0f && tempC <= 85.0f &&
         humidityPct >= 0.0f && humidityPct <= 100.0f;
}
#endif
