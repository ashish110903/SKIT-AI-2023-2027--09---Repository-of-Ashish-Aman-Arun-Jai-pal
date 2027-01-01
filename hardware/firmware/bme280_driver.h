// Minimal BME280 driver over I2C. A failed read is reported as invalid, never replaced by sample values.
#ifndef BME280_DRIVER_H
#define BME280_DRIVER_H
#include <Arduino.h>
#include <Wire.h>

#include "node_logic.h"

class Bme280 {
 public:
  bool begin(int sda, int scl) {
    Wire.begin(sda, scl);
    Wire.setTimeOut(50);
    ready_ = false;
    for (uint8_t address : {0x76, 0x77}) {
      address_ = address;
      uint8_t id = 0;
      if (read(0xD0, &id, 1) && id == 0x60) return ready_ = loadCalibration();
    }
    return false;
  }

  bool ready() const { return ready_; }

  Measurement measure() {
    Measurement result = {false, 0, 0, 0};
    if (!ready_) return result;
    // One forced measurement at 1x oversampling.
    if (!write(0xF2, 0x01) || !write(0xF4, 0x25)) return fail(result);
    uint8_t status = 0x08;
    for (int i = 0; i < 20 && (status & 0x08); ++i) {
      delay(2);
      if (!read(0xF3, &status, 1)) return fail(result);
    }
    uint8_t d[8];
    if ((status & 0x08) || !read(0xF7, d, 8)) return fail(result);
    int32_t rawP = ((int32_t)d[0] << 12) | ((int32_t)d[1] << 4) | (d[2] >> 4);
    int32_t rawT = ((int32_t)d[3] << 12) | ((int32_t)d[4] << 4) | (d[5] >> 4);
    int32_t rawH = ((int32_t)d[6] << 8) | d[7];
    if (rawP == 0x80000 || rawT == 0x80000) return fail(result);
    int32_t fine = bmeFineTemperature(cal_, rawT);
    float t = bmeTemperatureC(fine), p = bmePressureHpa(cal_, fine, rawP), h = bmeHumidityPct(cal_, fine, rawH);
    if (!plausible(p, t, h)) return fail(result);
    result = {true, lroundf(p * 10), lroundf(t * 10), lroundf(h * 10)};
    return result;
  }

 private:
  Measurement fail(Measurement m) {
    ready_ = false;  // the main loop will try to start the sensor again
    return m;
  }
  bool write(uint8_t reg, uint8_t value) {
    Wire.beginTransmission(address_);
    Wire.write(reg);
    Wire.write(value);
    return Wire.endTransmission() == 0;
  }
  bool read(uint8_t reg, uint8_t *out, size_t n) {
    Wire.beginTransmission(address_);
    Wire.write(reg);
    if (Wire.endTransmission(false) != 0) return false;
    if (Wire.requestFrom(address_, n) != n) return false;
    for (size_t i = 0; i < n; ++i) out[i] = Wire.read();
    return true;
  }
  bool loadCalibration() {
    uint8_t a[26], b[7];
    if (!read(0x88, a, 26) || !read(0xE1, b, 7)) return false;
    auto u = [&](int i) { return (uint16_t)(a[i] | (a[i + 1] << 8)); };
    cal_.t1 = u(0); cal_.t2 = u(2); cal_.t3 = u(4);
    cal_.p1 = u(6); cal_.p2 = u(8); cal_.p3 = u(10); cal_.p4 = u(12); cal_.p5 = u(14);
    cal_.p6 = u(16); cal_.p7 = u(18); cal_.p8 = u(20); cal_.p9 = u(22);
    cal_.h1 = a[25];
    cal_.h2 = (int16_t)(b[0] | (b[1] << 8));
    cal_.h3 = b[2];
    cal_.h4 = (int16_t)((int8_t)b[3] * 16 | (b[4] & 0x0F));
    cal_.h5 = (int16_t)((int8_t)b[5] * 16 | (b[4] >> 4));
    cal_.h6 = (int8_t)b[6];
    return cal_.t1 != 0 && cal_.p1 != 0;
  }

  Bme280Calibration cal_ = {};
  uint8_t address_ = 0x76;
  bool ready_ = false;
};
#endif
