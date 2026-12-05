
//Dos sensores de flexion + IMU + DRV2605 en guante haptico

#include <Wire.h>
#include <Adafruit_DRV2605.h>

const int PIN_FLEX1 = 0;
const int PIN_FLEX2 = 1;
const int PIN_SDA = 8;
const int PIN_SCL = 9;
const uint8_t MPU_ADDR = 0X68;

const unsigned long PERIODO_US = 20000;
const float ALPHA = 0.98;
const float ACC_LSB = 16384.0;
const float GYR_LSB = 131.0;
const int N_CALIB = 500;

// ---------------- Estado ----------------
Adafruit_DRV2605 drv;
bool  drvOk = false;

float roll = 0.0, pitch = 0.0;
float gxBias = 0.0, gyBias = 0.0;
unsigned long tPrev = 0;

String rxBuf = "";

// ---------------- MPU6050 ----------------
void mpuWrite(uint8_t reg, uint8_t val) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(reg);
  Wire.write(val);
  Wire.endTransmission();
}

bool mpuInit() {
  Wire.beginTransmission(MPU_ADDR);
  if (Wire.endTransmission() != 0) return false;
  mpuWrite(0x6B, 0x00);   // PWR_MGMT_1: despertar
  mpuWrite(0x1A, 0x03);   // CONFIG: filtro pasa-bajas digital ~44 Hz
  mpuWrite(0x1B, 0x00);   // GYRO_CONFIG: +-250 deg/s
  mpuWrite(0x1C, 0x00);   // ACCEL_CONFIG: +-2 g
  return true;
}

// Lee acelerometro (g) y giroscopio (deg/s)
void mpuRead(float &ax, float &ay, float &az, float &gx, float &gy, float &gz) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x3B);                       // ACCEL_XOUT_H
  Wire.endTransmission(false);
  Wire.requestFrom(MPU_ADDR, (uint8_t)14);

  int16_t raw[7];
  for (int i = 0; i < 7; i++) {
    raw[i] = (Wire.read() << 8) | Wire.read();
  }
  ax = raw[0] / ACC_LSB;
  ay = raw[1] / ACC_LSB;
  az = raw[2] / ACC_LSB;
  // raw[3] es temperatura
  gx = raw[4] / GYR_LSB;
  gy = raw[5] / GYR_LSB;
  gz = raw[6] / GYR_LSB;

  // Montaje de canto: el eje Y del sensor apunta hacia arriba
  float tA = ay;
  ay = -az;
  az = tA;
  float tG = gy;
  gy = -gz;
  gz = tG;
}

void calibrarGiro() {
  float ax, ay, az, gx, gy, gz;
  float sx = 0, sy = 0;
  for (int i = 0; i < N_CALIB; i++) {
    mpuRead(ax, ay, az, gx, gy, gz);
    sx += gx;
    sy += gy;
    delay(2);
  }
  gxBias = sx / N_CALIB;
  gyBias = sy / N_CALIB;
}

void inicializarAngulos() {
  float ax, ay, az, gx, gy, gz;
  mpuRead(ax, ay, az, gx, gy, gz);
  roll  = atan2(ay, az) * RAD_TO_DEG;
  pitch = atan2(-ax, sqrt(ay * ay + az * az)) * RAD_TO_DEG;
}

// ---------------- Flex ----------------
int leerFlex(int pin) {
  long suma = 0;
  for (int i = 0; i < 8; i++) suma += analogRead(pin);
  return suma / 8;
}

// ---------------- DRV2605 ----------------
void hapticEfecto(int efecto) {
  if (!drvOk) return;
  if (efecto <= 0) {
    drv.stop();
    return;
  }
  if (efecto > 123) efecto = 123;
  drv.setWaveform(0, efecto);
  drv.setWaveform(1, 0);        // fin de secuencia
  drv.go();
}

// Lee comandos "H<n>\n" sin bloquear
void leerComandos() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (rxBuf.length() > 1 && rxBuf[0] == 'H') {
        hapticEfecto(rxBuf.substring(1).toInt());
      }
      rxBuf = "";
    } else if (rxBuf.length() < 16) {
      rxBuf += c;
    }
  }
}

// ---------------- Setup / Loop ----------------
void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.setTxTimeoutMS(0);   // para que no bloquee si el puerto serie no esta abierto
  analogReadResolution(12);
  analogSetPinAttenuation(PIN_FLEX1, ADC_11db);   // rango ~0-3.3 V
  analogSetPinAttenuation(PIN_FLEX2, ADC_11db);   // rango ~0-3.3 V

  Wire.begin(PIN_SDA, PIN_SCL);
  Wire.setClock(400000);
  Wire.setWireTimeout(10);
  
  if (!mpuInit()) {
    Serial.println("# ERROR: MPU6050 no responde en 0x68");
  }

  drvOk = drv.begin();
  if (drvOk) {
    drv.selectLibrary(1);                 // libreria ERM
    drv.setMode(DRV2605_MODE_INTTRIG);    // disparo por software (go())
    // Si tu actuador es LRA en vez de ERM: drv.useLRA(); y selectLibrary(6);
  } else {
    Serial.println("# ERROR: DRV2605 no responde en 0x5A");
  }

  Serial.println("# Calibrando giroscopio, no muevas el guante...");
  calibrarGiro();
  inicializarAngulos();
  Serial.println("# Listo");

  hapticEfecto(1);   // click de arranque
  tPrev = micros();
}

void loop() {
  leerComandos();

  unsigned long ahora = micros();
  if (ahora - tPrev < PERIODO_US) return;
  float dt = (ahora - tPrev) / 1e6;
  tPrev = ahora;

  float ax, ay, az, gx, gy, gz;
  mpuRead(ax, ay, az, gx, gy, gz);
  gx -= gxBias;
  gy -= gyBias;

  // Angulos del acelerometro
  float rollAcc  = atan2(ay, az) * RAD_TO_DEG;
  float pitchAcc = atan2(-ax, sqrt(ay * ay + az * az)) * RAD_TO_DEG;

  // Filtro complementario
  if (rollAcc - roll > 180.0) rollAcc -= 360.0;
  if (rollAcc - roll < -180.0) rollAcc += 360.0;
  roll  = ALPHA * (roll  + gx * dt) + (1.0 - ALPHA) * rollAcc;
  if (roll > 180.0) roll -= 360.0;
  if (roll < -180.0) roll += 360.0;
  pitch = ALPHA * (pitch + gy * dt) + (1.0 - ALPHA) * pitchAcc;

  int flex1 = leerFlex(PIN_FLEX1);
  int flex2 = leerFlex(PIN_FLEX2);

  Serial.print(flex1);
  Serial.print(',');
  Serial.print(flex2);
  Serial.print(',');
  Serial.print(roll, 2);
  Serial.print(',');
  Serial.println(pitch, 2);
}