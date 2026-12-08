//coche: recibe el guante por esp-now y mueve los motores con lo que manda la rasp

#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#if __has_include(<esp_arduino_version.h>)
#include <esp_arduino_version.h>
#endif

const int LED = 2;
const uint8_t CANAL = 1;

//motores (MDD10A, pwm + dir)
const int M1_PWM = 27, M1_DIR = 14;
const int M2_PWM = 25, M2_DIR = 26;
const int PWM_FREQ = 20000;
const int PWM_RES = 8;

//se ajustan con la prueba de ruedas en el aire
const bool IZQ_ES_M1 = true;
const int SIGNO_IZQ = -1;
const int SIGNO_DER = -1;

//si no llega M en este tiempo se paran
const unsigned long TIMEOUT_MOTORES_MS = 300;
unsigned long tUltimoM = 0;
bool motoresActivos = false;

//tiene que ser igual al del guante
typedef struct __attribute__((packed)) {
  uint32_t seq;
  int16_t flex1;
  int16_t flex2;
  float roll;
  float pitch;
} PaqueteGuante;

PaqueteGuante paquete;
volatile bool hayPaquete = false;
uint8_t macGuante[6];
volatile bool guanteConocido = false;
bool peerAgregado = false;
portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;

String rxBuf = "";

//pwm para core 2.x y 3.x/4.x
void pwmSetup(int pin, int canal) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcAttach(pin, PWM_FREQ, PWM_RES);
#else
  ledcSetup(canal, PWM_FREQ, PWM_RES);
  ledcAttachPin(pin, canal);
#endif
}

void pwmEscribir(int pin, int canal, int duty) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(pin, duty);
#else
  ledcWrite(canal, duty);
#endif
}

void setMotor(int pinPwm, int pinDir, int canal, int vel) {
  vel = constrain(vel, -255, 255);
  digitalWrite(pinDir, vel >= 0 ? HIGH : LOW);
  pwmEscribir(pinPwm, canal, abs(vel));
}

void moverRuedas(int izq, int der) {
  izq *= SIGNO_IZQ;
  der *= SIGNO_DER;
  if (IZQ_ES_M1) {
    setMotor(M1_PWM, M1_DIR, 0, izq);
    setMotor(M2_PWM, M2_DIR, 1, der);
  } else {
    setMotor(M1_PWM, M1_DIR, 0, der);
    setMotor(M2_PWM, M2_DIR, 1, izq);
  }
}

//esp-now, aqui solo se copia el paquete
void guardarPaquete(const uint8_t *mac, const uint8_t *data, int len) {
  if (len != sizeof(PaqueteGuante)) return;
  portENTER_CRITICAL(&mux);
  memcpy(&paquete, data, sizeof(paquete));
  if (!guanteConocido) {
    memcpy(macGuante, mac, 6);
    guanteConocido = true;
  }
  hayPaquete = true;
  portEXIT_CRITICAL(&mux);
}

#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
void onRecv(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
  guardarPaquete(info->src_addr, data, len);
}
#else
void onRecv(const uint8_t *mac, const uint8_t *data, int len) {
  guardarPaquete(mac, data, len);
}
#endif

void agregarGuante() {
  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, macGuante, 6);
  peer.channel = CANAL;
  peer.encrypt = false;
  if (esp_now_add_peer(&peer) == ESP_OK) {
    peerAgregado = true;
    Serial.printf("# Guante conectado: %02X:%02X:%02X:%02X:%02X:%02X\n",
                  macGuante[0], macGuante[1], macGuante[2],
                  macGuante[3], macGuante[4], macGuante[5]);
  }
}

//comandos de la rasp: H<n> y M,izq,der
void procesarComando() {
  if (rxBuf.length() > 1 && rxBuf[0] == 'H' && peerAgregado) {
    uint8_t efecto = rxBuf.substring(1).toInt();
    esp_now_send(macGuante, &efecto, 1);
  } else if (rxBuf.startsWith("M,")) {
    int c2 = rxBuf.indexOf(',', 2);
    if (c2 > 2) {
      int izq = rxBuf.substring(2, c2).toInt();
      int der = rxBuf.substring(c2 + 1).toInt();
      moverRuedas(izq, der);
      tUltimoM = millis();
      motoresActivos = true;
    }
  }
}

void leerComandos() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      procesarComando();
      rxBuf = "";
    } else if (rxBuf.length() < 32) {
      rxBuf += c;
    }
  }
}

void setup() {
  //motores parados lo antes posible
  pinMode(M1_DIR, OUTPUT);
  pinMode(M2_DIR, OUTPUT);
  pwmSetup(M1_PWM, 0);
  pwmSetup(M2_PWM, 1);
  moverRuedas(0, 0);

  pinMode(LED, OUTPUT);
  Serial.begin(115200);
  delay(500);

  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  esp_wifi_set_channel(CANAL, WIFI_SECOND_CHAN_NONE);

  if (esp_now_init() != ESP_OK) {
    Serial.println("# ERROR: no se pudo iniciar ESP-NOW");
  } else {
    esp_now_register_recv_cb(onRecv);
  }

  Serial.println("# Coche listo");
}

void loop() {
  leerComandos();

  //watchdog de motores
  if (motoresActivos && millis() - tUltimoM > TIMEOUT_MOTORES_MS) {
    moverRuedas(0, 0);
    motoresActivos = false;
    Serial.println("# Motores parados (sin comandos)");
  }

  if (guanteConocido && !peerAgregado) {
    agregarGuante();
  }

  if (hayPaquete) {
    PaqueteGuante p;
    portENTER_CRITICAL(&mux);
    p = paquete;
    hayPaquete = false;
    portEXIT_CRITICAL(&mux);

    //a la rasp con prefijo G
    Serial.printf("G,%d,%d,%.2f,%.2f\n", p.flex1, p.flex2, p.roll, p.pitch);
    digitalWrite(LED, !digitalRead(LED));
  }
}