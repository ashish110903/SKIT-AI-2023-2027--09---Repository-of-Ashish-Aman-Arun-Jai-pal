// Cloudburst sensor node: ESP32 + BME280 + tipping-bucket rain gauge + SX1276 LoRa.
// Educational prototype, not a certified warning device.
#include <Arduino.h>

#include "bme280_driver.h"
#include "lora_sx1276.h"
#include "node_logic.h"
#include "rain_gauge_isr.h"

#ifndef STATION_ID
#define STATION_ID "STN-01"
#endif

// GPIO34 is input-only and has NO internal pull-up. A 10k resistor to 3.3 V is required.
const int RAIN_PIN = 34;
const int BUZZER_PIN = 26;
const int LED_PIN = 25;
const int SDA_PIN = 21, SCL_PIN = 22;
const int LORA_CS = 5, LORA_RESET = 14;

// Set to the ADC pin of a 1:2 battery divider once it is fitted. -1 sends "NA".
const int BATTERY_PIN = -1;
const int LOW_BATTERY_MV = 3500;

const uint32_t SEND_INTERVAL_MS = 30000;
const uint32_t SAMPLE_INTERVAL_MS = 60000;
const uint32_t SENSOR_RETRY_MS = 30000;
const uint32_t REMOTE_ALARM_HOLD_MS = 600000;  // silence if the gateway stops confirming

Bme280 bme;
Sx1276 radio;
LinkManager loraLink;
TrendTracker trend;
Measurement latest = {false, 0, 0, 0};
bool remoteAlarm = false, alarmOn = false, radioOk = false;
uint32_t lastSend = 0, lastSample = 0, lastSensorTry = 0, remoteAlarmAt = 0;
char frame[128];
size_t frameLength = 0;

int32_t batteryMv() { return BATTERY_PIN < 0 ? -1 : analogReadMilliVolts(BATTERY_PIN) * 2; }

void readSensors(uint32_t now) {
  if (!bme.ready() && now - lastSensorTry >= SENSOR_RETRY_MS) {
    lastSensorTry = now;
    Serial.println(bme.begin(SDA_PIN, SCL_PIN) ? F("[BME280] started") : F("[BME280][ERR] not responding"));
  }
  latest = bme.measure();
}

void updateAlarm(uint32_t now) {
  if (remoteAlarm && now - remoteAlarmAt > REMOTE_ALARM_HOLD_MS) remoteAlarm = false;
  bool wanted = remoteAlarm || localWarning(trend.rainRate(MM_PER_TIP), trend.pressureRate());
  if (wanted != alarmOn) {
    alarmOn = wanted;
    Serial.println(alarmOn ? F("[ALARM] on") : F("[ALARM] off"));
    if (!alarmOn) noTone(BUZZER_PIN);
  }
  static uint32_t lastBeep = 0;
  digitalWrite(LED_PIN, alarmOn && (now / 250) % 2);
  if (alarmOn && now - lastBeep >= 500) {
    lastBeep = now;
    tone(BUZZER_PIN, 2400, 250);
  }
}

void preparePacket(uint32_t now) {
  loraLink.queue();
  int32_t battery = batteryMv();
  uint8_t flags = 0;
  if (!latest.valid) flags |= FLAG_BME_FAIL;
  if (loraLink.takeRecovered()) flags |= FLAG_LORA_RECOVERED;
  if (battery >= 0 && battery < LOW_BATTERY_MV) flags |= FLAG_LOW_BATTERY;
  if (alarmOn) flags |= FLAG_ALARM_ACTIVE;
  frameLength = buildUplink(frame, sizeof frame, STATION_ID, loraLink.sequence(), now / 1000, tipCount, latest,
                            battery, flags);
}

void runLink(uint32_t now) {
  switch (loraLink.poll(now)) {
    case LinkManager::TRANSMIT:
      Serial.println(frame);
      // A failed send is handled by the acknowledgement timeout.
      if (radioOk && radio.send(frame, frameLength)) radio.listen();
      break;
    case LinkManager::RESTART_RADIO:
      radioOk = radio.begin(LORA_CS, LORA_RESET);
      Serial.println(radioOk ? F("[LORA] radio restarted") : F("[LORA][ERR] SX1276 not responding"));
      loraLink.radioRestarted(radioOk, millis());
      break;
    case LinkManager::NONE:
      break;
  }
  char reply[80];
  if (radioOk && radio.receive(reply, sizeof reply)) {
    bool alarm = false;
    if (parseAck(reply, STATION_ID, loraLink.sequence(), &alarm)) {
      loraLink.acknowledged();
      remoteAlarm = alarm;
      remoteAlarmAt = now;
    }
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(RAIN_PIN, INPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(LED_PIN, OUTPUT);
  attachInterrupt(digitalPinToInterrupt(RAIN_PIN), onRainTip, FALLING);

  bool sensorOk = bme.begin(SDA_PIN, SCL_PIN);
  radioOk = radio.begin(LORA_CS, LORA_RESET);
  Serial.printf("[INIT] station=%s bme280=%s lora=%s\n", STATION_ID, sensorOk ? "OK" : "FAIL",
                radioOk ? "OK" : "FAIL");
  latest = bme.measure();
  trend.add(tipCount, latest.valid, latest.pressureX10 / 10.0f);
  lastSample = lastSensorTry = millis();
  lastSend = millis() - SEND_INTERVAL_MS;
}

void loop() {
  uint32_t now = millis();
  if (now - lastSample >= SAMPLE_INTERVAL_MS) {
    lastSample = now;
    readSensors(now);
    trend.add(tipCount, latest.valid, latest.pressureX10 / 10.0f);
  }
  updateAlarm(now);
  if (loraLink.idle() && now - lastSend >= SEND_INTERVAL_MS) {
    lastSend = now;
    readSensors(now);
    preparePacket(now);
  }
  runLink(now);
  delay(5);
}
