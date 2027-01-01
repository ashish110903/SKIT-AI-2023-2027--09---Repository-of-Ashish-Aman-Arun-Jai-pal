// Cloudburst sensor node: ESP32 + BME280 + tipping-bucket rain gauge + SX1276 LoRa.
// Educational prototype, not a certified warning device.
#include <Arduino.h>
#include <Preferences.h>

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
CalibrationSession calibration;
StuckDetector stuck;
Preferences settings;
float mmPerTip = DEFAULT_MM_PER_TIP;
bool resetAfterHang = false;
Measurement latest = {false, 0, 0, 0};
bool remoteAlarm = false, alarmOn = false, radioOk = false;
uint32_t lastSend = 0, lastSample = 0, lastSensorTry = 0, remoteAlarmAt = 0;
char frame[128];
size_t frameLength = 0;

int32_t batteryMv() { return BATTERY_PIN < 0 ? -1 : analogReadMilliVolts(BATTERY_PIN) * 2; }

uint32_t rainTips() { return calibration.rainTips(tipCount); }

void readSensors(uint32_t now) {
  if (!bme.ready() && now - lastSensorTry >= SENSOR_RETRY_MS) {
    lastSensorTry = now;
    Serial.println(bme.begin(SDA_PIN, SCL_PIN) ? F("[BME280] started") : F("[BME280][ERR] not responding"));
  }
  latest = bme.measure();
}

void updateAlarm(uint32_t now) {
  if (remoteAlarm && now - remoteAlarmAt > REMOTE_ALARM_HOLD_MS) remoteAlarm = false;
  bool wanted = remoteAlarm || localWarning(trend.rainRate(mmPerTip), trend.pressureRate());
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
  if (stuck.stuck()) flags |= FLAG_BME_STUCK;
  if (calibration.active()) flags |= FLAG_CALIBRATING;
  if (resetAfterHang) flags |= FLAG_RESET_AFTER_HANG;
  frameLength = buildUplink(frame, sizeof frame, STATION_ID, loraLink.sequence(), now / 1000, rainTips(), latest,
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
      resetAfterHang = false;  // the backend has been told
      remoteAlarm = alarm;
      remoteAlarmAt = now;
    }
  }
}

void saveMmPerTip(float value) {
  mmPerTip = value;
  bool saved = settings.putFloat("mmtip", value) == sizeof(float);
  Serial.printf("[CAL] %.4f mm per tip %s\n", mmPerTip, saved ? "saved" : "NOT saved, it will be lost at restart");
  Serial.printf("[CAL] now send it to the backend: PUT /api/v1/stations/%s/calibration {\"mm_per_tip\": %.4f}\n",
                STATION_ID, mmPerTip);
}

void printDiagnostics(uint32_t now) {
  Serial.printf("[DIAG] station=%s uptime_s=%lu last_reset=%d free_heap=%lu\n", STATION_ID, (unsigned long)(now / 1000),
                (int)esp_reset_reason(), (unsigned long)ESP.getFreeHeap());
  Serial.printf("[DIAG] bme280=%s", !latest.valid ? "FAIL" : stuck.stuck() ? "NOT CHANGING" : "OK");
  if (latest.valid) {
    Serial.printf(" pressure=%.1f hPa temperature=%.1f C humidity=%.1f %%", latest.pressureX10 / 10.0f,
                  latest.tempX10 / 10.0f, latest.humidityX10 / 10.0f);
  }
  Serial.printf("\n[DIAG] rain_tips=%lu pin=%s mm_per_tip=%.4f calibration=%s\n", (unsigned long)rainTips(),
                digitalRead(RAIN_PIN) ? "HIGH (normal)" : "LOW (bucket switch closed or no pull-up)", mmPerTip,
                calibration.active() ? "running" : "off");
  Serial.printf("[DIAG] lora=%s link=%s failed_rounds=%lu last_rssi=%d\n", radioOk ? "OK" : "FAIL",
                loraLink.healthy() ? "OK" : "NO ACKNOWLEDGEMENT", (unsigned long)loraLink.failures(),
                radioOk ? radio.rssi() : 0);
  int32_t battery = batteryMv();
  if (battery < 0) Serial.println(F("[DIAG] battery=not measured"));
  else Serial.printf("[DIAG] battery=%ld mV\n", (long)battery);
}

void runCommand(const char *line, uint32_t now) {
  Command command = parseCommand(line);
  switch (command.type) {
    case CMD_EMPTY:
      break;
    case CMD_DIAG:
      printDiagnostics(now);
      break;
    case CMD_CAL_START:
      calibration.start(tipCount, now);
      Serial.println(F("[CAL] started. Rain is not counted now. Pour the water slowly, then type: cal stop <ml> <cm2>"));
      break;
    case CMD_CAL_STOP: {
      if (!calibration.active()) {
        Serial.println(F("[CAL] type \"cal start\" first"));
        break;
      }
      uint32_t tips = calibration.stop(tipCount);
      float value = calibratedMmPerTip(command.a, command.b, tips);
      Serial.printf("[CAL] %lu tips counted\n", (unsigned long)tips);
      if (tips >= 10 && validMmPerTip(value)) saveMmPerTip(value);
      else Serial.println(F("[CAL] not saved: at least 10 tips and a result from 0.05 to 2.0 mm are needed"));
      break;
    }
    case CMD_SET_MM:
      saveMmPerTip(command.a);
      break;
    case CMD_BAD:
      Serial.println(F("Commands: diag | cal start | cal stop <ml> <cm2> | set mmtip <mm>"));
      break;
  }
}

void readConsole(uint32_t now) {
  static char line[48];
  static size_t used = 0;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\r') continue;
    if (c != '\n') {
      if (used < sizeof line - 1) line[used++] = c;
      continue;
    }
    line[used] = 0;
    used = 0;
    runCommand(line, now);
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(RAIN_PIN, INPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(LED_PIN, OUTPUT);
  attachInterrupt(digitalPinToInterrupt(RAIN_PIN), onRainTip, FALLING);

  esp_reset_reason_t reason = esp_reset_reason();
  resetAfterHang = reason == ESP_RST_TASK_WDT || reason == ESP_RST_INT_WDT || reason == ESP_RST_WDT || reason == ESP_RST_PANIC;
  settings.begin("cloudburst", false);
  float saved = settings.getFloat("mmtip", DEFAULT_MM_PER_TIP);
  if (validMmPerTip(saved)) mmPerTip = saved;

  bool sensorOk = bme.begin(SDA_PIN, SCL_PIN);
  radioOk = radio.begin(LORA_CS, LORA_RESET);
  Serial.printf("[INIT] station=%s bme280=%s lora=%s\n", STATION_ID, sensorOk ? "OK" : "FAIL",
                radioOk ? "OK" : "FAIL");
  latest = bme.measure();
  trend.add(rainTips(), latest.valid, latest.pressureX10 / 10.0f);
  lastSample = lastSensorTry = millis();
  lastSend = millis() - SEND_INTERVAL_MS;
  enableLoopWDT();  // restart the node if loop() ever stops running
}

void loop() {
  uint32_t now = millis();
  if (now - lastSample >= SAMPLE_INTERVAL_MS) {
    lastSample = now;
    readSensors(now);
    trend.add(rainTips(), latest.valid, latest.pressureX10 / 10.0f);
    stuck.add(latest);
  }
  readConsole(now);
  if (calibration.expired(now)) {
    calibration.stop(tipCount);
    Serial.println(F("[CAL] ended after one hour without a result"));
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
