/*
 * esp32_sensor.ino
 *
 * Samples 4x EMG channels (m1, m2, m3, grav) at 2000 Hz (500 us period)
 * using a hardware timer, and streams them over serial as fixed-size
 * binary frames for the Python-side preprocessing + TFLite inference
 * pipeline (predict.py).
 *
 * m1, m2, m3 (pins 32/33/34) are used as-is (no on-device filtering).
 * grav (pin 35) is the channel that gets the bandpass/rectify/envelope
 * chain applied on the Python side (see metadata.json).
 *
 * Frame format (14 bytes, little-endian):
 *   [0]     uint8_t   SYNC_BYTE (0xAA)
 *   [1:5]   uint32_t  seq            (rolling sample counter)
 *   [5:7]   uint16_t  m1             (raw ADC, 0-4095)
 *   [7:9]   uint16_t  m2             (raw ADC, 0-4095)
 *   [9:11]  uint16_t  m3             (raw ADC, 0-4095)
 *   [11:13] uint16_t  grav           (raw ADC, 0-4095)
 *   [13]    uint8_t   checksum       (XOR of bytes [1:13])
 */

// ---------------- Config ----------------
#define PIN_M1        32   // ADC1_CH4
#define PIN_M2        33   // ADC1_CH5
#define PIN_M3        34   // ADC1_CH6
#define PIN_GRAV      35   // ADC1_CH7

#define SAMPLE_RATE_HZ   2000
#define TIMER_PERIOD_US  (1000000 / SAMPLE_RATE_HZ)   // 500 us

#define SERIAL_BAUD      921600
#define SYNC_BYTE        0xAA

// ---------------- State ----------------
hw_timer_t *timer = NULL;
volatile bool sampleReady = false;
volatile uint32_t seqCounter = 0;

#pragma pack(push, 1)
struct Frame {
  uint8_t  sync;
  uint32_t seq;
  uint16_t m1;
  uint16_t m2;
  uint16_t m3;
  uint16_t grav;
  uint8_t  checksum;
};
#pragma pack(pop)

// ---------------- Timer ISR ----------------
void IRAM_ATTR onTimer() {
  sampleReady = true;
  seqCounter++;
}

// ---------------- Setup ----------------
void setup() {
  Serial.begin(SERIAL_BAUD);

  analogReadResolution(12); // 0-4095
  pinMode(PIN_M1, INPUT);
  pinMode(PIN_M2, INPUT);
  pinMode(PIN_M3, INPUT);
  pinMode(PIN_GRAV, INPUT);

  // Hardware timer: core 3.x API — timerBegin takes the tick frequency
  // directly (1 MHz = 1us ticks), timerAttachInterrupt no longer takes an
  // edge argument, and timerAlarm() replaces timerAlarmWrite+timerAlarmEnable.
  timer = timerBegin(1000000);                       // 1MHz (1us ticks)
  timerAttachInterrupt(timer, &onTimer);
  timerAlarm(timer, TIMER_PERIOD_US, true, 0);        // autoreload, infinite reloads
}

// ---------------- Main loop ----------------
void loop() {
  if (!sampleReady) return;
  sampleReady = false;

  Frame f;
  f.sync = SYNC_BYTE;
  f.seq  = seqCounter;
  f.m1   = analogRead(PIN_M1);
  f.m2   = analogRead(PIN_M2);
  f.m3   = analogRead(PIN_M3);
  f.grav = analogRead(PIN_GRAV);

  // checksum = XOR of all payload bytes (seq..grav), excludes sync byte
  uint8_t *bytes = (uint8_t *)&f;
  uint8_t chk = 0;
  for (int i = 1; i < 13; i++) chk ^= bytes[i];
  f.checksum = chk;

  Serial.write((uint8_t *)&f, sizeof(Frame));
}

