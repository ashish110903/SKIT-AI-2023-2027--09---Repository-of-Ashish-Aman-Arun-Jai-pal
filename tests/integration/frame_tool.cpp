// frame_tool build <station> <seq> <uptime> <tips> <p|NA>   -> prints an uplink made by the firmware code
// frame_tool ack <station> <seq> <frame>                    -> prints 0/1 for the alarm bit, or BAD
#include "../../hardware/firmware/node_logic.h"
int main(int argc, char **argv) {
  if (argc == 7 && !strcmp(argv[1], "build")) {
    bool ok = strcmp(argv[6], "NA") != 0;
    Measurement m = {ok, ok ? atoi(argv[6]) : 0, 95, 965};
    char out[128];
    if (!buildUplink(out, sizeof out, argv[2], atoi(argv[3]), atoi(argv[4]), atoi(argv[5]), m, 3900, ok ? 0 : 1)) return 1;
    puts(out);
    return 0;
  }
  bool alarm = false;
  if (argc == 5 && !strcmp(argv[1], "ack")) {
    puts(parseAck(argv[4], argv[2], atoi(argv[3]), &alarm) ? (alarm ? "1" : "0") : "BAD");
    return 0;
  }
  return 2;
}
