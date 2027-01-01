#ifndef RAIN_GAUGE_ISR_H
#define RAIN_GAUGE_ISR_H
#include <Arduino.h>

// Used until a bench calibration is saved with "cal stop" or "set mmtip".
const float DEFAULT_MM_PER_TIP = 0.2794;

volatile uint32_t tipCount = 0;
volatile uint32_t lastTipTime = 0;

void IRAM_ATTR onRainTip() {
  uint32_t now = millis();
  if (now - lastTipTime > 100) {  // a bucket cannot tip twice within 100 ms
    tipCount = tipCount + 1;
    lastTipTime = now;
  }
}
#endif
