// Minimal SX1276 LoRa driver over SPI. begin() succeeds only when the chip answers.
#ifndef LORA_SX1276_H
#define LORA_SX1276_H
#include <Arduino.h>
#include <SPI.h>

// Check the current WPC licence-exempt band and power limits before transmitting in India,
// and use a module and antenna made for the chosen frequency.
#ifndef LORA_FREQUENCY_HZ
#define LORA_FREQUENCY_HZ 433000000UL
#endif
#ifndef LORA_POWER_DBM
#define LORA_POWER_DBM 10  // 2 to 17
#endif

class Sx1276 {
 public:
  bool begin(int cs, int reset) {
    cs_ = cs;
    pinMode(cs_, OUTPUT);
    digitalWrite(cs_, HIGH);
    pinMode(reset, OUTPUT);
    digitalWrite(reset, LOW);
    delay(10);
    digitalWrite(reset, HIGH);
    delay(10);
    SPI.begin(18, 19, 23, cs_);
    if (read(0x42) != 0x12) return false;  // chip version
    write(0x01, 0x80);                     // sleep, LoRa mode
    delay(10);
    uint64_t frf = ((uint64_t)LORA_FREQUENCY_HZ << 19) / 32000000;
    write(0x06, frf >> 16);
    write(0x07, frf >> 8);
    write(0x08, frf);
    write(0x0E, 0);
    write(0x0F, 0);
    write(0x0C, 0x23);                            // maximum receive gain
    write(0x09, 0x80 | (LORA_POWER_DBM - 2));     // PA_BOOST
    write(0x1D, 0x72);                            // 125 kHz, coding rate 4/5
    write(0x1E, 0x94);                            // SF9, CRC on
    write(0x26, 0x04);                            // automatic gain
    write(0x39, 0x12);                            // private network
    write(0x01, 0x81);                            // standby
    return read(0x01) == 0x81;
  }

  // Sends and waits for the chip to report completion.
  bool send(const char *data, size_t length) {
    if (length == 0 || length > 250) return false;
    write(0x01, 0x81);
    write(0x12, 0xFF);
    write(0x0D, 0);
    for (size_t i = 0; i < length; ++i) write(0x00, data[i]);
    write(0x22, length);
    write(0x01, 0x83);
    for (uint32_t start = millis(); millis() - start < 2000; delay(2)) {
      if (read(0x12) & 0x08) {
        write(0x12, 0xFF);
        return true;
      }
    }
    write(0x01, 0x81);
    return false;
  }

  void listen() {
    write(0x12, 0xFF);
    write(0x0D, 0);
    write(0x01, 0x85);
  }

  // Returns the number of bytes received, or 0. Packets with a CRC error are dropped.
  size_t receive(char *out, size_t size) {
    uint8_t irq = read(0x12);
    if (!(irq & 0x40)) return 0;
    write(0x12, 0xFF);
    size_t length = read(0x13);
    if ((irq & 0x20) || length == 0 || length >= size) return 0;
    write(0x0D, read(0x10));
    for (size_t i = 0; i < length; ++i) out[i] = read(0x00);
    out[length] = 0;
    return length;
  }

  float snr() { return static_cast<int8_t>(read(0x19)) / 4.0f; }
  int rssi() { return read(0x1A) - (LORA_FREQUENCY_HZ < 779000000UL ? 164 : 157); }

 private:
  uint8_t transfer(uint8_t address, uint8_t value) {
    SPI.beginTransaction(SPISettings(8000000, MSBFIRST, SPI_MODE0));
    digitalWrite(cs_, LOW);
    SPI.transfer(address);
    uint8_t result = SPI.transfer(value);
    digitalWrite(cs_, HIGH);
    SPI.endTransaction();
    return result;
  }
  uint8_t read(uint8_t reg) { return transfer(reg & 0x7F, 0); }
  void write(uint8_t reg, uint8_t value) { transfer(reg | 0x80, value); }
  int cs_ = 5;
};
#endif
