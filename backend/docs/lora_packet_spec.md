# LoRa packet format

Text frames shared by `hardware/firmware/node_logic.h` and `backend/services/lora_frames.py`.

- Uplink: `$CB,1,<station>,<sequence>,<uptime s>,<total tips>,<hPa x10>,<C x10>,<%RH x10>,<battery mV>,<flags hex>*<checksum>`
- Acknowledgement: `$AK,1,<station>,<sequence>,<alarm 0 or 1>*<checksum>`

The checksum is the XOR of all characters between `$` and `*`, as two hex digits. A value that could not be read is `NA`.

| Flag | Meaning |
|---|---|
| 01 | BME280 not responding |
| 02 | LoRa link recovered |
| 04 | Low battery |
| 08 | Local alarm sounding |
| 10 | BME280 readings are not changing |
| 20 | Rain gauge calibration running |
| 40 | Restarted after a program fault |
