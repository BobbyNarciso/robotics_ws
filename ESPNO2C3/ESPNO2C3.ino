#include <WiFi.h>
#include <esp_now.h>

uint8_t mac_coche[] = {0xF4, 0x65, 0x0B, 0x47, 0xC8, 0x04};
int contador = 0;

void setup() {
  Serial.begin(115200);
  WiFi.mode(WIFI_STA);

  if (esp_now_init() != ESP_OK) {
    Serial.println("Error al iniciar ESP-NOW");
    return;
  }

  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, mac_coche, 6);
  peer.channel = 0;
  peer.encrypt = false;
  if (esp_now_add_peer(&peer) != ESP_OK) {
    Serial.println("Error al agregar el coche");
  }
}

void loop() {
  contador++;
  esp_err_t r = esp_now_send(mac_coche, (uint8_t *)&contador, sizeof(contador));
  Serial.printf("Enviado %d -> %s\n", contador, r == ESP_OK ? "OK" : "ERROR");
  delay(500);
}