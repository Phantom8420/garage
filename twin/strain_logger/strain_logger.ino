// DRAFT - engineering analysis, not validated for safety-critical use.
// Streams raw HX711 counts from one strain-gauge bridge as "millis,counts" lines at 115200 baud.
// Board: any 5 V Arduino (Uno tested by nobody yet). HX711 channel A, gain 128, RATE pin low (10 Hz).
// No calibration happens here: the logger converts counts to strain with a shunt calibration.

const uint8_t PIN_DOUT = 3;
const uint8_t PIN_SCK = 2;

void setup() {
  pinMode(PIN_SCK, OUTPUT);
  pinMode(PIN_DOUT, INPUT);
  digitalWrite(PIN_SCK, LOW);
  Serial.begin(115200);
  Serial.println("# DRAFT - engineering analysis, not validated for safety-critical use.");
  Serial.println("# millis,counts");
}

long readCounts() {
  while (digitalRead(PIN_DOUT) == HIGH) {}  // conversion ready when DOUT goes low
  unsigned long value = 0;
  noInterrupts();  // SCK high for more than 60 us powers the HX711 down
  for (uint8_t i = 0; i < 24; i++) {
    digitalWrite(PIN_SCK, HIGH);
    delayMicroseconds(1);
    value = (value << 1) | digitalRead(PIN_DOUT);
    digitalWrite(PIN_SCK, LOW);
    delayMicroseconds(1);
  }
  digitalWrite(PIN_SCK, HIGH);  // 25th pulse: channel A, gain 128 for the next reading
  delayMicroseconds(1);
  digitalWrite(PIN_SCK, LOW);
  interrupts();
  if (value & 0x800000UL) value |= 0xFF000000UL;  // sign-extend 24-bit two's complement
  return (long)value;
}

void loop() {
  long counts = readCounts();
  Serial.print(millis());
  Serial.print(',');
  Serial.println(counts);
}
