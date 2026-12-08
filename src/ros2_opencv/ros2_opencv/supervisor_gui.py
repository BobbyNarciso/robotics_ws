import json
import os
import re
import sys
from datetime import datetime

import cv2
import rclpy
from cv_bridge import CvBridge
from rclpy.node import Node
from sensor_msgs.msg import Image
from std_msgs.msg import Bool, Empty, String

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QImage, QPixmap, QColor, QPalette
from PyQt6.QtWidgets import (QApplication, QMainWindow, QLabel, QPushButton,
                             QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
                             QFormLayout, QComboBox, QTextEdit, QListWidget, QMessageBox,
                             QTableWidget, QTableWidgetItem, QHeaderView, QSizePolicy)

#ID del ArUco -> nombre de la maquina (ajustar si los IDs de la pista son otros)
MAQUINAS = {1: 'Motor HYK', 2: 'CNC', 3: 'Tanque', 4: 'Codo'}
ESTADOS = ['OK', 'Atención', 'Falla', 'Emergencia']
OCURRENCIAS = ['Tornillos en el suelo', 'Fuga', 'Ruido anormal', 'Sobrecalentamiento', 'Obstáculo en la línea']
RUTA_INFORMES = os.path.expanduser('~/informes_inspeccion.json')


class SupervisorGuiNode(Node):

    def __init__(self):
        super().__init__('supervisor_gui')
        self.bridgeObject = CvBridge()
        self.remoto_pub = self.create_publisher(Bool, '/inspeccion/modo_remoto', 10)
        self.continuar_pub = self.create_publisher(Empty, '/inspeccion/continuar', 10)
        self.paro_pub = self.create_publisher(Bool, '/inspeccion/paro', 10)

        self.create_subscription(String, '/inspeccion/alerta', self.alerta_callback, 10)
        self.funcion_alerta = None   #La ventana pone aqui que hacer con cada alerta

        self.create_subscription(Image, 'topic_camera_image', self.imagen_callback, 1)
        self.ultimo_frame = None     #Ultima imagen de la camara

    def publicar_bool(self, publisher, valor):
        msg = Bool()
        msg.data = valor
        publisher.publish(msg)

    def alerta_callback(self, msg):
        if self.funcion_alerta is not None:
            self.funcion_alerta(msg.data)

    def imagen_callback(self, msg):
        self.ultimo_frame = self.bridgeObject.imgmsg_to_cv2(msg, desired_encoding='bgr8')


class VentanaSupervisor(QMainWindow):

    def __init__(self, nodo):
        super().__init__()
        self.nodo = nodo
        self.setWindowTitle('Supervisor de inspección')

        central = QWidget()
        self.setCentralWidget(central)
        principal = QHBoxLayout(central)
        columna = QVBoxLayout()      #Izquierda: modo, botones y camara
        derecha = QVBoxLayout()      #Derecha: informes
        principal.addLayout(columna, 3)
        principal.addLayout(derecha, 2)

        #Estado
        self.lbl_modo = QLabel('Modo: AUTOMÁTICO')
        columna.addWidget(self.lbl_modo)
        self.lbl_alerta = QLabel('Sin alertas')
        columna.addWidget(self.lbl_alerta)

        #Botones de modo en una fila
        fila = QHBoxLayout()
        self.btn_remoto = QPushButton('Control remoto')
        self.btn_fin_remoto = QPushButton('Terminar remoto')
        self.btn_continuar = QPushButton('Continuar ruta')
        fila.addWidget(self.btn_remoto)
        fila.addWidget(self.btn_fin_remoto)
        fila.addWidget(self.btn_continuar)
        columna.addLayout(fila)

        self.btn_paro = QPushButton('PARO DE EMERGENCIA')
        columna.addWidget(self.btn_paro)

        #Camara
        self.marco_camara = QGroupBox('Cámara')
        layout_camara = QVBoxLayout(self.marco_camara)
        self.lbl_camara = QLabel('Esperando imagen...')
        self.lbl_camara.setMinimumSize(800, 600)
        self.lbl_camara.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.lbl_camara.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_camara.setStyleSheet('background-color: black; color: white;')
        layout_camara.addWidget(self.lbl_camara)
        columna.addWidget(self.marco_camara)

        #Informes
        self.informes = self.cargar_informes()
        marco_informe = QGroupBox('Informe de máquina')
        form = QFormLayout(marco_informe)

        self.cmb_maquina = QComboBox()
        self.cmb_maquina.addItems(self.nombres())
        form.addRow('Máquina:', self.cmb_maquina)

        self.cmb_estado = QComboBox()
        self.cmb_estado.addItems(ESTADOS)
        form.addRow('Estado:', self.cmb_estado)

        self.txt_notas = QTextEdit()
        self.txt_notas.setFixedHeight(90)
        form.addRow('Notas:', self.txt_notas)

        self.btn_guardar = QPushButton('Guardar informe')
        form.addRow('', self.btn_guardar)

        self.cmb_ocurrencia = QComboBox()
        self.cmb_ocurrencia.setEditable(True)   #Se puede escribir otra
        self.cmb_ocurrencia.addItems(OCURRENCIAS)
        self.cmb_ocurrencia.setCurrentText('')
        form.addRow('Ocurrencia:', self.cmb_ocurrencia)

        self.btn_ocurrencia = QPushButton('Agregar ocurrencia')
        form.addRow('', self.btn_ocurrencia)

        self.lst_historial = QListWidget()
        form.addRow('Historial:', self.lst_historial)

        derecha.addWidget(marco_informe)

        #Resumen de la planta
        marco_resumen = QGroupBox('Resumen de la planta')
        layout_resumen = QVBoxLayout(marco_resumen)
        self.tabla = QTableWidget(0, 4)
        self.tabla.setHorizontalHeaderLabels(['Máquina', 'Estado', 'Última actualización', 'Ocurrencias'])
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)        #Solo lectura
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows) #Selecciona filas completas
        layout_resumen.addWidget(self.tabla)
        derecha.addWidget(marco_resumen)

        #Conectar cada boton con su funcion
        self.btn_remoto.clicked.connect(self.remoto)
        self.btn_fin_remoto.clicked.connect(self.terminar_remoto)
        self.btn_continuar.clicked.connect(self.continuar)
        self.btn_paro.clicked.connect(self.paro_emergencia)
        self.cmb_maquina.currentIndexChanged.connect(self.mostrar_informe)
        self.btn_guardar.clicked.connect(self.guardar_informe)
        self.btn_ocurrencia.clicked.connect(self.agregar_ocurrencia)
        self.tabla.cellDoubleClicked.connect(self.abrir_desde_tabla)

        self.paro = False
        self.modo_previo = 'AUTOMÁTICO'
        self.btn_paro.setStyleSheet('background-color: #c62828; color: white; font-size: 16px; font-weight: bold; padding: 8px;')
        self.nodo.funcion_alerta = self.manejar_alerta
        self.actualizar_modo('AUTOMÁTICO')
        self.mostrar_informe()
        self.actualizar_tabla()

        #Timer que deja a ROS procesar sus mensajes
        self.timer = QTimer()
        self.timer.timeout.connect(self.ciclo)
        self.timer.start(30)   #ms

    def ciclo(self):
        rclpy.spin_once(self.nodo, timeout_sec=0)
        self.mostrar_camara()

    def mostrar_camara(self):
        frame = self.nodo.ultimo_frame
        if frame is None:
            return
        self.nodo.ultimo_frame = None
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        alto, ancho, _ = rgb.shape
        if self.modo == 'REMOTO':
            #Cruz al centro como guia para manejar
            cv2.line(rgb, (ancho // 2, 0), (ancho // 2, alto), (0, 150, 255), 2)
            cv2.line(rgb, (ancho // 2 - 30, alto // 2), (ancho // 2 + 30, alto // 2), (0, 150, 255), 2)
        imagen = QImage(rgb.data, ancho, alto, 3 * ancho, QImage.Format.Format_RGB888).copy()
        pixmap = QPixmap.fromImage(imagen).scaled(self.lbl_camara.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                                  Qt.TransformationMode.SmoothTransformation)
        self.lbl_camara.setPixmap(pixmap)

    #Informes
    def cargar_informes(self):
        informes = {}
        if os.path.exists(RUTA_INFORMES):
            with open(RUTA_INFORMES) as f:
                informes = json.load(f)
        for id_m, nombre in [(0, 'General / pasillo')] + list(MAQUINAS.items()):
            informes.setdefault(str(id_m), {'nombre': nombre, 'estado': 'OK', 'notas': '',
                                            'actualizado': '-', 'ocurrencias': []})
        return informes

    def guardar_archivo(self):
        with open(RUTA_INFORMES, 'w') as f:
            json.dump(self.informes, f, indent=2, ensure_ascii=False)

    def nombres(self):
        return [f'{k} - {self.informes[k]["nombre"]}' for k in sorted(self.informes, key=int)]

    def id_seleccionado(self):
        return self.cmb_maquina.currentText().split(' - ')[0]

    def ahora(self):
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    def mostrar_informe(self, *args):
        inf = self.informes[self.id_seleccionado()]
        self.cmb_estado.setCurrentText(inf['estado'])
        self.txt_notas.setPlainText(inf['notas'])
        self.lst_historial.clear()
        for o in reversed(inf['ocurrencias']):
            self.lst_historial.addItem(f'{o["fecha"]}  {o["texto"]}')

    def guardar_informe(self):
        inf = self.informes[self.id_seleccionado()]
        inf['estado'] = self.cmb_estado.currentText()
        inf['notas'] = self.txt_notas.toPlainText().strip()
        inf['actualizado'] = self.ahora()
        self.guardar_archivo()
        self.actualizar_tabla()
        self.nodo.get_logger().info(f'Informe guardado: {inf["nombre"]} -> {inf["estado"]}')
        if inf['estado'] == 'Emergencia' and not self.paro:
            respuesta = QMessageBox.question(self, 'Emergencia', '¿Activar el paro de emergencia del robot?')
            if respuesta == QMessageBox.StandardButton.Yes:
                self.paro_emergencia()

    def agregar_ocurrencia(self):
        texto = self.cmb_ocurrencia.currentText().strip()
        if not texto:
            QMessageBox.warning(self, 'Ocurrencia', 'Escribe o elige una ocurrencia.')
            return
        inf = self.informes[self.id_seleccionado()]
        inf['ocurrencias'].append({'fecha': self.ahora(), 'texto': texto})
        inf['actualizado'] = self.ahora()
        self.guardar_archivo()
        self.actualizar_tabla()
        self.mostrar_informe()
        self.cmb_ocurrencia.setCurrentText('')
        self.nodo.get_logger().warn(f'Ocurrencia en {inf["nombre"]}: {texto}')

    def actualizar_tabla(self):
        colores = {'OK': '#c8e6c9', 'Atención': '#fff9c4', 'Falla': '#ffcc80', 'Emergencia': '#ef9a9a'}
        claves = sorted(self.informes, key=int)
        self.tabla.setRowCount(len(claves))
        for fila, k in enumerate(claves):
            inf = self.informes[k]
            valores = [inf['nombre'], inf['estado'], inf['actualizado'], str(len(inf['ocurrencias']))]
            for col, valor in enumerate(valores):
                celda = QTableWidgetItem(valor)
                celda.setBackground(QColor(colores.get(inf['estado'], 'white')))
                celda.setForeground(QColor('black'))
                self.tabla.setItem(fila, col, celda)

    def abrir_desde_tabla(self, fila, columna):
        self.cmb_maquina.setCurrentIndex(fila)

    #Modos del robot
    def actualizar_modo(self, modo):
        self.modo = modo
        colores = {'AUTOMÁTICO': '#2e7d32', 'DETENIDO': '#f9a825', 'REMOTO': '#1565c0', 'PARO': '#c62828'}
        self.lbl_modo.setText(f'Modo: {modo}')
        self.lbl_modo.setStyleSheet(f'background-color: {colores[modo]}; color: white; '
                                    'font-size: 20px; font-weight: bold; padding: 8px;')
        self.btn_remoto.setEnabled(modo == 'DETENIDO')
        self.btn_fin_remoto.setEnabled(modo == 'REMOTO')
        self.btn_continuar.setEnabled(modo in ('DETENIDO', 'REMOTO'))
        if modo == 'REMOTO':
            self.marco_camara.setTitle('Cámara - CONTROL REMOTO (mantén LB)')
            self.marco_camara.setStyleSheet('QGroupBox { border: 3px solid #1565c0; font-weight: bold; color: #1565c0; margin-top: 10px; }')
        else:
            self.marco_camara.setTitle('Cámara')
            self.marco_camara.setStyleSheet('')

    def manejar_alerta(self, texto):
        self.lbl_alerta.setText(texto)
        self.lbl_alerta.setStyleSheet('background-color: #fff59d; color: black; font-size: 14px; padding: 6px;')
        #Abre el informe de la maquina de la alerta
        m = re.search(r'#(\d+)', texto)
        if m and m.group(1) in self.informes:
            indice = self.cmb_maquina.findText(f'{m.group(1)} - {self.informes[m.group(1)]["nombre"]}')
            self.cmb_maquina.setCurrentIndex(indice)
        if self.paro:
            self.modo_previo = 'DETENIDO'
        else:
            self.actualizar_modo('DETENIDO')
        QApplication.beep()
        self.raise_()
        self.activateWindow()

    def remoto(self):
        self.nodo.publicar_bool(self.nodo.remoto_pub, True)
        self.actualizar_modo('REMOTO')

    def terminar_remoto(self):
        self.nodo.publicar_bool(self.nodo.remoto_pub, False)
        self.actualizar_modo('DETENIDO')

    def continuar(self):
        respuesta = QMessageBox.question(self, 'Continuar', '¿Continuar la ruta de inspección?')
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        self.nodo.publicar_bool(self.nodo.remoto_pub, False)
        self.nodo.continuar_pub.publish(Empty())
        self.lbl_alerta.setText('Sin alertas')
        self.lbl_alerta.setStyleSheet('')
        self.actualizar_modo('AUTOMÁTICO')

    def paro_emergencia(self):
        self.paro = not self.paro
        self.nodo.publicar_bool(self.nodo.paro_pub, self.paro)
        if self.paro:
            self.modo_previo = self.modo
            self.btn_paro.setText('QUITAR PARO')
            self.btn_paro.setStyleSheet('background-color: #424242; color: white; font-size: 16px; font-weight: bold; padding: 8px;')
            self.actualizar_modo('PARO')
        else:
            self.btn_paro.setText('PARO DE EMERGENCIA')
            self.btn_paro.setStyleSheet('background-color: #c62828; color: white; font-size: 16px; font-weight: bold; padding: 8px;')
            self.actualizar_modo(self.modo_previo)


def main(args=None):
    rclpy.init(args=args)
    app = QApplication(sys.argv)

    #Tema oscuro
    app.setStyle('Fusion')
    paleta = QPalette()
    paleta.setColor(QPalette.ColorRole.Window, QColor('#1e1e1e'))          #Fondo de la ventana
    paleta.setColor(QPalette.ColorRole.WindowText, QColor('white'))        #Texto de etiquetas
    paleta.setColor(QPalette.ColorRole.Base, QColor('#2b2b2b'))            #Fondo de campos, listas y tabla
    paleta.setColor(QPalette.ColorRole.AlternateBase, QColor('#333333'))
    paleta.setColor(QPalette.ColorRole.Text, QColor('white'))              #Texto dentro de campos
    paleta.setColor(QPalette.ColorRole.Button, QColor('#3a3a3a'))          #Botones
    paleta.setColor(QPalette.ColorRole.ButtonText, QColor('white'))
    paleta.setColor(QPalette.ColorRole.Highlight, QColor('#1565c0'))       #Seleccion
    paleta.setColor(QPalette.ColorRole.HighlightedText, QColor('white'))
    app.setPalette(paleta)

    nodo = SupervisorGuiNode()
    ventana = VentanaSupervisor(nodo)
    ventana.show()
    app.exec()
    nodo.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()