// LoRa gateway: ESP32 + SX1276 connected by USB to the computer that runs the backend.
//   radio -> USB:  RX,<rssi>,<snr>,<frame>
//   USB -> radio:  TX,<frame>
#include <Arduino.h>

#include "lora_sx1276.h"

Sx1276 radio;
bool ready = false;
uint32_t lastTry = 0;
char line[100];
size_t used = 0;

void startRadio() {
  lastTry = millis();
  ready = radio.begin(5, 14);
  Serial.println(ready ? F("INFO,radio ready") : F("ERROR,SX1276 not responding"));
  if (ready) radio.listen();
}

void setup() {
  Serial.begin(115200);
  startRadio();
}

void loop() {
  if (!ready && millis() - lastTry > 10000) startRadio();
  char packet[160];
  if (ready && radio.receive(packet, sizeof packet)) {
    Serial.printf("RX,%d,%.2f,%s\n", radio.rssi(), radio.snr(), packet);
  }
  while (Serial.available()) {
    char c = Serial.read();
    if (c != '\n') {
      if (used < sizeof line - 1) line[used++] = c;
      continue;
    }
    line[used] = 0;
    if (ready && used > 3 && used < sizeof line - 1 && strncmp(line, "TX,", 3) == 0) {
      ready = radio.send(line + 3, used - 3);
      if (ready) radio.listen();
    }
    used = 0;
  }
  delay(2);
}
