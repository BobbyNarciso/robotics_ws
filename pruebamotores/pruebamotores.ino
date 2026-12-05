/*
 * test_motores_simple.ino — Prueba mínima de motores, sin necesita monitor serial.
 * Driver Cytron MDD10A (PWM1/DIR1/PWM2/DIR2).
 *
 * Al encender: esperar 3 s y repetir en ciclo:
 *   Motor 1 adelante 2 s -> atrás 2 s -> Motor 2 adelante 2 s -> atrás 2 s -> pausa 3 s
 * LED GPIO2 encendido = algún motor debería estar girando.
 */
#if __has_include(<esp_arduino_version.h>)
#include <esp_arduino_version.h>
#endif

const int M1_PWM = 27, M1_DIR = 14;
const int M2_PWM = 25, M2_DIR = 26;
const int LED = 2;
const int VEL = 150;   // 0..255

void pwmInit(int pin, int ch) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcAttach(pin, 20000, 8);
#else
  ledcSetup(ch, 20000, 8);
  ledcAttachPin(pin, ch);
#endif
}

void pwmOut(int pin, int ch, int duty) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(pin, duty);
#else
  ledcWrite(ch, duty);
#endif
}

void mover(int pwmPin, int ch, int dirPin, int vel, const char *txt) {
  digitalWrite(dirPin, vel >= 0 ? HIGH : LOW);
  pwmOut(pwmPin, ch, abs(vel));
  digitalWrite(LED, vel != 0);
  if (txt) Serial.println(txt);
}

void setup() {
  pinMode(M1_DIR, OUTPUT); pinMode(M2_DIR, OUTPUT); pinMode(LED, OUTPUT);
  pwmInit(M1_PWM, 0); pwmInit(M2_PWM, 1);
  mover(M1_PWM, 0, M1_DIR, 0, nullptr);
  mover(M2_PWM, 1, M2_DIR, 0, nullptr);
  Serial.begin(115200);
  delay(3000);
}

void loop() {
  mover(M1_PWM, 0, M1_DIR,  VEL, "Motor 1 adelante"); delay(2000);
  mover(M1_PWM, 0, M1_DIR, -VEL, "Motor 1 atras");    delay(2000);
  mover(M1_PWM, 0, M1_DIR,  0,   "Motor 1 stop");     delay(500);
  mover(M2_PWM, 1, M2_DIR,  VEL, "Motor 2 adelante"); delay(2000);
  mover(M2_PWM, 1, M2_DIR, -VEL, "Motor 2 atras");    delay(2000);
  mover(M2_PWM, 1, M2_DIR,  0,   "Motor 2 stop");     delay(3000);
}