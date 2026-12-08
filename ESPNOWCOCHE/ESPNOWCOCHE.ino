//receptor del guante en el coche: recibe por esp-now y lo pasa por serial a la rasp

#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#if __has_include(<esp_arduino_version.h>)
#include <esp_arduino_version.h>
#endif

const int LED = 2;
const uint8_t CANAL = 1;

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

//para poder mandarle vibraciones al guante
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

//H<n> que llega de la rasp, se manda al guante
void leerComandos() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (rxBuf.length() > 1 && rxBuf[0] == 'H' && peerAgregado) {
        uint8_t efecto = rxBuf.substring(1).toInt();
        esp_now_send(macGuante, &efecto, 1);
      }
      rxBuf = "";
    } else if (rxBuf.length() < 32) {
      rxBuf += c;
    }
  }
}

void setup() {
  pinMode(LED, OUTPUT);
  Serial.begin(115200);
  delay(500);

  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  esp_wifi_set_channel(CANAL, WIFI_SECOND_CHAN_NONE);

  if (esp_now_init() != ESP_OK) {
    Serial.println("# ERROR: no se pudo iniciar ESP-NOW");
    return;
  }
  esp_now_register_recv_cb(onRecv);

  Serial.println("# Receptor listo, esperando al guante...");
}

void loop() {
  leerComandos();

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
    digitalWrite(LED, !digitalRead(LED));   //parpadea con cada paquete
  }
}