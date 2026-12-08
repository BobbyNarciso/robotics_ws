//Dos sensores de flexion + IMU + DRV2605 en guante haptico, manda todo por esp-now al coche

#include <Wire.h>
#include <Adafruit_DRV2605.h>
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <esp_arduino_version.h>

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

//esp-now
uint8_t mac_coche[] = {0xF4, 0x65, 0x0B, 0x47, 0xC8, 0x04};
const uint8_t CANAL = 1;

//tiene que ser igual al del coche
typedef struct __attribute__((packed)) {
  uint32_t seq;
  int16_t flex1;
  int16_t flex2;
  float roll;
  float pitch;
} PaqueteGuante;

uint32_t seq = 0;
volatile int efectoPendiente = -1;

Adafruit_DRV2605 drv;
bool  drvOk = false;

float roll = 0.0, pitch = 0.0;
float gxBias = 0.0, gyBias = 0.0;
unsigned long tPrev = 0;

String rxBuf = "";

//mpu
void mpuWrite(uint8_t reg, uint8_t val) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(reg);
  Wire.write(val);
  Wire.endTransmission();
}

bool mpuInit() {
  Wire.beginTransmission(MPU_ADDR);
  if (Wire.endTransmission() != 0) return false;
  mpuWrite(0x6B, 0x00);   //despertarla
  mpuWrite(0x1A, 0x03);   //filtro ~44hz
  mpuWrite(0x1B, 0x00);   //giro +-250
  mpuWrite(0x1C, 0x00);   //acel +-2g
  return true;
}

void mpuRead(float &ax, float &ay, float &az, float &gx, float &gy, float &gz) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x3B);
  Wire.endTransmission(false);
  Wire.requestFrom(MPU_ADDR, (uint8_t)14);

  int16_t raw[7];
  for (int i = 0; i < 7; i++) {
    raw[i] = (Wire.read() << 8) | Wire.read();
  }
  ax = raw[0] / ACC_LSB;
  ay = raw[1] / ACC_LSB;
  az = raw[2] / ACC_LSB;
  //raw[3] es la temp
  gx = raw[4] / GYR_LSB;
  gy = raw[5] / GYR_LSB;
  gz = raw[6] / GYR_LSB;

  //la mpu va de canto, acomodo los ejes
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

//flex
int leerFlex(int pin) {
  long suma = 0;
  for (int i = 0; i < 8; i++) suma += analogRead(pin);
  return suma / 8;
}

//haptico
void hapticEfecto(int efecto) {
  if (!drvOk) return;
  if (efecto <= 0) {
    drv.stop();
    return;
  }
  if (efecto > 123) efecto = 123;
  drv.setWaveform(0, efecto);
  drv.setWaveform(1, 0);
  drv.go();
}

//H<n> por usb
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

//vibraciones que manda el coche, aqui solo se guarda
#if ESP_ARDUINO_VERSION_MAJOR >= 3
void al_recibir(const esp_now_recv_info_t *info, const uint8_t *datos, int largo) {
#else
void al_recibir(const uint8_t *mac, const uint8_t *datos, int largo) {
#endif
  if (largo == 1) efectoPendiente = datos[0];
}

void setupEspNow() {
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  esp_wifi_set_channel(CANAL, WIFI_SECOND_CHAN_NONE);

  if (esp_now_init() != ESP_OK) {
    Serial.println("# ERROR: no se pudo iniciar ESP-NOW");
    return;
  }
  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, mac_coche, 6);
  peer.channel = CANAL;
  peer.encrypt = false;
  if (esp_now_add_peer(&peer) != ESP_OK) {
    Serial.println("# ERROR: no se pudo agregar el coche");
  }
  esp_now_register_recv_cb(al_recibir);
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.setTxTimeoutMs(0);
  analogReadResolution(12);
  analogSetPinAttenuation(PIN_FLEX1, ADC_11db);
  analogSetPinAttenuation(PIN_FLEX2, ADC_11db);

  Wire.begin(PIN_SDA, PIN_SCL);
  Wire.setClock(400000);
  Wire.setTimeOut(10);

  if (!mpuInit()) {
    Serial.println("# ERROR: MPU6050 no responde en 0x68");
  }

  drvOk = drv.begin();
  if (drvOk) {
    drv.selectLibrary(1);
    drv.setMode(DRV2605_MODE_INTTRIG);
    //si es LRA: drv.useLRA(); y selectLibrary(6);
  } else {
    Serial.println("# ERROR: DRV2605 no responde en 0x5A");
  }

  setupEspNow();

  Serial.println("# Calibrando giroscopio, no muevas el guante...");
  calibrarGiro();
  inicializarAngulos();
  Serial.println("# Listo");

  hapticEfecto(1);
  tPrev = micros();
}

void loop() {
  leerComandos();

  if (efectoPendiente >= 0) {
    hapticEfecto(efectoPendiente);
    efectoPendiente = -1;
  }

  unsigned long ahora = micros();
  if (ahora - tPrev < PERIODO_US) return;
  float dt = (ahora - tPrev) / 1e6;
  tPrev = ahora;

  float ax, ay, az, gx, gy, gz;
  mpuRead(ax, ay, az, gx, gy, gz);
  gx -= gxBias;
  gy -= gyBias;

  float rollAcc  = atan2(ay, az) * RAD_TO_DEG;
  float pitchAcc = atan2(-ax, sqrt(ay * ay + az * az)) * RAD_TO_DEG;

  //complementario, con lo de +-180 para que no brinque
  if (rollAcc - roll > 180.0) rollAcc -= 360.0;
  if (rollAcc - roll < -180.0) rollAcc += 360.0;
  roll  = ALPHA * (roll  + gx * dt) + (1.0 - ALPHA) * rollAcc;
  if (roll > 180.0) roll -= 360.0;
  if (roll < -180.0) roll += 360.0;
  pitch = ALPHA * (pitch + gy * dt) + (1.0 - ALPHA) * pitchAcc;

  int flex1 = leerFlex(PIN_FLEX1);
  int flex2 = leerFlex(PIN_FLEX2);

  //al coche
  PaqueteGuante p;
  p.seq = seq++;
  p.flex1 = flex1;
  p.flex2 = flex2;
  p.roll = roll;
  p.pitch = pitch;
  esp_now_send(mac_coche, (uint8_t *)&p, sizeof(p));

  //debug por usb
  Serial.print(flex1);
  Serial.print(',');
  Serial.print(flex2);
  Serial.print(',');
  Serial.print(roll, 2);
  Serial.print(',');
  Serial.println(pitch, 2);
}