#include <Arduino.h>

#define RAIN_PIN 34
#define BUZZER_PIN 26
#define LED_PIN 25

#define LORA_TIMEOUT_MS 5000UL
#define LORA_MAX_RETRIES 3
#define SENSOR_FAIL_THRESHOLD 3
#define ALARM_COOLDOWN_MS 15000UL

struct NodeDiagnostics {
  bool bme280Ok;
  bool loraOk;
  uint8_t sensorFailCount;
  uint8_t loraRetryCount;
  bool alarmActive;
  unsigned long alarmActivatedAtMs;
  unsigned long lastPacketAckMs;
};

NodeDiagnostics nodeDiag = {false, false, 0, 0, false, 0, 0};

uint8_t computeChecksum(const char *payload, size_t len) {
  uint8_t cs = 0;
  for (size_t i = 0; i < len; ++i) {
    cs ^= static_cast<uint8_t>(payload[i]);
  }
  return cs;
}

bool validateLoRaPacket(const char *packet, size_t len) {
  if (packet == nullptr || len < 8 || len > 128) {
    Serial.println(F("[LORA][ERR] Invalid packet length"));
    return false;
  }
  if (packet[0] != '$' || packet[len - 1] != '\n') {
    Serial.println(F("[LORA][ERR] Missing framing delimiters"));
    return false;
  }
  return true;
}

bool initSensors() {
  pinMode(RAIN_PIN, INPUT_PULLUP);
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);
  digitalWrite(LED_PIN, LOW);

  // Educational prototype self-check hook for BME280 & LoRa SX1276
  nodeDiag.bme280Ok = true;
  nodeDiag.loraOk = true;
  Serial.println(F("[INIT] Rain GPIO34, Buzzer GPIO26, LED GPIO25 configured"));
  Serial.println(F("[INIT] Sensor & LoRa diagnostic hooks ready (prototype mode)"));
  return nodeDiag.bme280Ok && nodeDiag.loraOk;
}

void reportCommunicationStatus() {
  Serial.print(F("[DIAG] bme280="));
  Serial.print(nodeDiag.bme280Ok ? F("OK") : F("FAIL"));
  Serial.print(F(" lora="));
  Serial.print(nodeDiag.loraOk ? F("OK") : F("DEGRADED"));
  Serial.print(F(" sensor_fails="));
  Serial.print(nodeDiag.sensorFailCount);
  Serial.print(F(" lora_retries="));
  Serial.print(nodeDiag.loraRetryCount);
  Serial.print(F(" alarm="));
  Serial.println(nodeDiag.alarmActive ? F("ACTIVE") : F("IDLE"));
}

void activateAlarm(const char *reason) {
  if (!nodeDiag.alarmActive) {
    nodeDiag.alarmActive = true;
    nodeDiag.alarmActivatedAtMs = millis();
    digitalWrite(BUZZER_PIN, HIGH);
    digitalWrite(LED_PIN, HIGH);
    Serial.print(F("[ALARM][ON] Reason: "));
    Serial.println(reason);
  }
}

void resetAlarm(bool manualReset) {
  if (nodeDiag.alarmActive) {
    unsigned long elapsed = millis() - nodeDiag.alarmActivatedAtMs;
    if (manualReset || elapsed >= ALARM_COOLDOWN_MS) {
      nodeDiag.alarmActive = false;
      digitalWrite(BUZZER_PIN, LOW);
      digitalWrite(LED_PIN, LOW);
      Serial.println(manualReset ? F("[ALARM][RESET] Manual reset") : F("[ALARM][RESET] Cooldown elapsed"));
    }
  }
}

bool handleLoRaTimeout() {
  nodeDiag.loraRetryCount++;
  Serial.print(F("[LORA][WARN] ACK timeout, retry "));
  Serial.print(nodeDiag.loraRetryCount);
  Serial.print(F("/"));
  Serial.println(LORA_MAX_RETRIES);

  if (nodeDiag.loraRetryCount >= LORA_MAX_RETRIES) {
    nodeDiag.loraOk = false;
    Serial.println(F("[LORA][ERR] Max retries reached; entering recovery backoff"));
    return false;
  }
  return true;
}

void setup() {
  Serial.begin(115200);
  Serial.println(F("Cloudburst ESP32 Node Initializing (Educational Prototype)..."));
  if (!initSensors()) {
    Serial.println(F("[INIT][ERR] Sensor/LoRa initialization check failed"));
  }
  nodeDiag.lastPacketAckMs = millis();
}

void loop() {
  if ((millis() - nodeDiag.lastPacketAckMs) > LORA_TIMEOUT_MS) {
    if (!handleLoRaTimeout()) {
      nodeDiag.loraRetryCount = 0;
      nodeDiag.lastPacketAckMs = millis();
    }
  }
  resetAlarm(false);
  reportCommunicationStatus();
  delay(1000);
}
