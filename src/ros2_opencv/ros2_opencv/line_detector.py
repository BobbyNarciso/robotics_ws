import math

import cv2
import numpy as np
import rclpy

from geometry_msgs.msg import Twist
from rclpy.node import Node
from sensor_msgs.msg import Image
from std_msgs.msg import Empty, String
from cv_bridge import CvBridge


class LineDetectorNode(Node):

    def __init__(self):
        super().__init__('line_detector')
        self.bridgeObject = CvBridge()
        self.topicNameFrames = 'topic_camera_image'
        self.queueSize = 1   # solo procesa la imagen más reciente
        self.subscription = self.create_subscription(
            Image,
            self.topicNameFrames,
            self.listener_callbackFunction,
            self.queueSize)

        #debug
        self.recorte_pub = self.create_publisher(Image, '/debug/recorte', 1)
        self.mascara_pub = self.create_publisher(Image, '/debug/mascara', 1)
        self.camara_pub = self.create_publisher(Image, '/debug/camara', 1)

        self.ultimo_cx = None  # Variable para almacenar el último valor de cx
        self.area_min = 2000  #Ajusta según el área real de la cinta
        self.margen_abajo = 10  # pixeles de tolerancia en el borde inferior

        #self.area_bandera = 2000 # Ajustar según el área real de la bandera roja

        #Parada en los postes (por distancia al ArUco)
        self.frames_bandera = 0
        self.frames_bandera_final = 3 #Cuantos frames seguidos ve el ArUco cerca antes de pararse
        self.t_llegada = None  #Tiempo en que se detecto el poste
        self.t_parada = 2.0    #Segundos que sigue avanzando despues de detectarlo
        self.ultima_inspeccionada = None  #Numero de la ultima bandera inspeccionada (para no repetirla)

        self.continuar_sub = self.create_subscription(Empty, '/inspeccion/continuar', self.continuar_callback, 10)

        self.alerta_publisher = self.create_publisher(String, '/inspeccion/alerta', 10)
        self.notificado = False
        self.num_bandera = 0

        #Rincones
        self.modo_rincon = None   #None, 'avanzar' o 'girar'
        self.lado_giro = 0        #1 izquierda, -1 derecha
        self.t_rincon = None
        self.umbral_arr = 1000    #Si es menor ya no se tiene una linea al frente
        self.umbral_lado = 5000   #Mayor a esto hay una linea a la izquierda o derecha
        self.umbral_fin_giro = 1600 
        self.t_avance_rincon = 1.50 #Segundos que avanza antes de girar
        self.v_giro_rincon = 0.15
        self.t_max_giro = 6.0

        #ArUco de las banderas
        self.dic_aruco = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        if hasattr(cv2.aruco, 'ArucoDetector'):
            self.detector_aruco = cv2.aruco.ArucoDetector(self.dic_aruco, cv2.aruco.DetectorParameters())
        else:
            self.detector_aruco = None
            self.param_aruco = cv2.aruco.DetectorParameters_create()
        self.id_bandera = None

        #Modelo de camara estenopeica (pinhole) para la distancia al ArUco
        self.fov_horizontal = 1.2   #rad, el horizontal_fov de la camara en el URDF
        self.tam_aruco = 0.075       #m, lado real del ArUco
        self.umbral_dist = 0.45     #m, distancia al frente a la que empieza la parada
        self.offset_camara = 0.059  #m, la camara esta adelante del eje de las ruedas

        #Control
        self.cmd_publisher = self.create_publisher(Twist, '/cmd_vel_auto',10)
        self.v_linea = 0.04  #Comienzo m/s
        self.kp = 0.6 #Ganancia proporcional rad/s, orilla de control, ajusta según la respuesta del robot
        self.max_giro = 3.0 #rad/s velocidad angular
        self.fraccion_control = 0.6 #Desde que fraccion del recorte hacia abajo se calcula el centro de la linea

    def continuar_callback(self, msg):
        if self.t_llegada is not None:
            self.t_llegada = None
            self.frames_bandera = 0
            self.ultimo_cx = None
            self.notificado = False
            self.id_bandera = None
            self.get_logger().info('Inspección terminada. Continuando la ruta.')

    def listener_callbackFunction(self, imageMessage):
        frame = self.bridgeObject.imgmsg_to_cv2(imageMessage, desired_encoding='bgr8')

        # Manipulación de la imagen
        h, w = frame.shape[:2]
        recorte = frame[int(h*0.75):, :]  # Recortar la parte de abajo

        blur = cv2.GaussianBlur(recorte, (5, 5), 0)
        #Filtro de color
        hsv = cv2.cvtColor(blur, cv2.COLOR_BGR2HSV)

        #Mascara y morfología para la linea azul
        mascarablue = cv2.inRange(hsv, (92, 200, 100), (112, 255, 255))
        morfoblue = cv2.morphologyEx(mascarablue, cv2.MORPH_OPEN, np.ones((5,5), np.uint8))

        # Definición de los rangos de color para rojo (ya no se usa: la bandera ahora esta en un poste)
        #rojo_bajo1 = np.array([0, 100, 100])
        #rojo_alto1 = np.array([10, 255, 255])
        #rojo_bajo2 = np.array([160, 100, 100])
        #rojo_alto2 = np.array([179, 255, 255])

        #mascarared1 = cv2.inRange(hsv, (rojo_bajo1), (rojo_alto1))
        #mascarared2 = cv2.inRange(hsv, (rojo_bajo2), (rojo_alto2))
        #mascarared = cv2.bitwise_or(mascarared1, mascarared2)
        #morfored = cv2.morphologyEx(mascarared, cv2.MORPH_OPEN, np.ones((5,5), np.uint8))

        #Manipuacion de rincones
        alto_m, ancho_m = morfoblue.shape
        tercio = ancho_m // 3
        mitad = alto_m // 2

        zona_izq = morfoblue[:, :tercio]
        zona_der = morfoblue[:, 2*tercio:]
        zona_arr = morfoblue[:mitad, tercio:2*tercio]
        zona_aba = morfoblue[mitad:, tercio:2*tercio]

        izq = cv2.countNonZero(zona_izq)
        der = cv2.countNonZero(zona_der)
        arr = cv2.countNonZero(zona_arr)
        aba = cv2.countNonZero(zona_aba)

        #Localizacion de la linea y rincones conforme a la cantidad de pixeles detectados en cada zona
        self.get_logger().info(f'IZQ {izq}  ARR {arr}  ABA {aba}  DER {der}')

        #Lectura del ArUco
        gris = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if self.detector_aruco is not None:
            esquinas, ids, _ = self.detector_aruco.detectMarkers(gris)
        else:
            esquinas, ids, _ = cv2.aruco.detectMarkers(gris, self.dic_aruco, parameters=self.param_aruco)

        #Distancia a cada ArUco con el modelo de camara estenopeica (pinhole)
        #   distancia_al_frente = f * tamaño_real / tamaño_en_pixeles
        #   desplazamiento_lateral = (u - centro_x) * distancia_al_frente / f
        f = (w / 2) / math.tan(self.fov_horizontal / 2)   #distancia focal en pixeles (~468 para 640 de ancho)
        cercano = None   #(id, distancia_al_frente, desplazamiento_lateral)
        if ids is not None:
            cv2.aruco.drawDetectedMarkers(frame, esquinas, ids)
            for i in range(len(ids)):
                c = esquinas[i][0]   #4 esquinas (x, y)
                lado_px = np.mean([np.linalg.norm(c[k] - c[(k + 1) % 4]) for k in range(4)])
                if lado_px <= 0:
                    continue
                dist_frente = f * self.tam_aruco / lado_px
                u = c[:, 0].mean()
                desp_lat = (u - w / 2) * dist_frente / f
                id_i = int(ids[i][0])
                cv2.putText(frame, f'{dist_frente:.2f} m', (int(u) - 30, int(c[:, 1].min()) - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
                if cercano is None or dist_frente < cercano[1]:
                    cercano = (id_i, dist_frente, desp_lat)

            # Si el supervisor lo mueve a otra bandera, se actualiza el numero
            if self.notificado and cercano is not None and cercano[0] != self.id_bandera:
                self.id_bandera = cercano[0]
                self.get_logger().info(f'ArUco detectado: bandera {self.id_bandera}')

        #Cuenta cuantos frames seguidos ve un poste cerca (y que no sea el que acaba de inspeccionar)
        poste_cerca = (cercano is not None
                       and cercano[0] != self.ultima_inspeccionada
                       and cercano[1] < self.umbral_dist)
        if poste_cerca:
            self.frames_bandera += 1
        else:
            self.frames_bandera = 0

        if self.frames_bandera >= self.frames_bandera_final and self.t_llegada is None:
            self.t_llegada = self.get_clock().now()
            self.id_bandera = cercano[0]
            #Lo que falta para que el eje de las ruedas quede a la altura del poste
            self.get_logger().info(f'Poste {self.id_bandera} a {cercano[1]:.2f} m '
                                   f'(lateral {cercano[2]:.2f} m). Parando en {self.t_parada:.1f} s.')

        #Fijacion de centro de linea
        alto_rec = recorte.shape[0]
        #Solo la franja de abajo para el control P (la rama del rincon aparece primero arriba)
        inicio_control = int(alto_rec * self.fraccion_control)
        mascara_control = morfoblue[inicio_control:, :]
        alto_control = mascara_control.shape[0]
        ctrB, _ = cv2.findContours(mascara_control, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        #ctrB, _ = cv2.findContours(morfoblue, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        #ctrR, _ = cv2.findContours(morfored, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        #Seccion de deteccion de la bandera roja en el piso (reemplazada por la distancia al ArUco)
        #flag_final = False
        #for d in ctrR:
        #    area = cv2.contourArea(d)
        #    if area > self.area_bandera:
        #        x, y, bw, bh = cv2.boundingRect(d)
        #        if y + bh >= alto_rec * 0.5:   # borde interior de rojo
        #            flag_final = True
        #            cv2.rectangle(recorte, (x, y), (x + bw, y + bh), (0, 0, 255), 2)  # candidato en rojo

        #Si ya paso el tiempo de acercamiento, el robot esta detenido en el poste
        detenido = False
        if self.t_llegada is not None:
            transcurrido = (self.get_clock().now() - self.t_llegada).nanoseconds / 1e9
            detenido = transcurrido >= self.t_parada

        if not detenido:
            #Deteccion de rincon
            if self.modo_rincon is None and arr < self.umbral_arr:
                if izq > self.umbral_lado and izq > der * 3:
                    self.modo_rincon = 'avanzar'
                    self.lado_giro = 1
                    self.t_rincon = self.get_clock().now()
                    self.get_logger().info('Rincón a la izquierda')
                elif der > self.umbral_lado and der > izq * 3:
                    self.modo_rincon = 'avanzar'
                    self.lado_giro = -1
                    self.t_rincon = self.get_clock().now()
                    self.get_logger().info('Rincón a la derecha')

            if self.modo_rincon == 'avanzar':
                transcurrido_r = (self.get_clock().now() - self.t_rincon).nanoseconds / 1e9
                cmd = Twist()
                cmd.linear.x = self.v_linea
                self.cmd_publisher.publish(cmd)
                if transcurrido_r >= self.t_avance_rincon:
                    self.modo_rincon = 'girar'
                    self.t_rincon = self.get_clock().now()

            elif self.modo_rincon == 'girar':
                transcurrido_r = (self.get_clock().now() - self.t_rincon).nanoseconds / 1e9
                cmd = Twist()
                cmd.angular.z = self.lado_giro * self.v_giro_rincon
                self.cmd_publisher.publish(cmd)
                if arr > self.umbral_fin_giro or transcurrido_r >= self.t_max_giro:
                    self.modo_rincon = None
                    self.ultimo_cx = None
                    self.get_logger().info('Rincón terminado, siguiendo la línea')

            else:
                #Filtro de contornos por area y cercania al centro candidatura
                candidatos = []
                for c in ctrB:
                    area = cv2.contourArea(c)
                    if area > self.area_min * (1 - self.fraccion_control):   #la mascara de control es mas pequeña
                        x, y, bw, bh = cv2.boundingRect(c)
                        if y + bh >= alto_control - self.margen_abajo:      # toca la parte de abajo
                            M = cv2.moments(c)
                            if M['m00'] != 0:
                                cx = int(M['m10'] / M['m00'])
                                cy = int(M['m01'] / M['m00']) + inicio_control   #coordenada en el recorte
                                candidatos.append((c, cx, cy))
                                cv2.drawContours(recorte, [c], -1, (0, 165, 255), 1, offset=(0, inicio_control))  # candidato en naranja
                if candidatos:
                    if self.ultimo_cx is None:
                        # Primera vez: el más grande
                        max_line, cx, cy = max(candidatos, key=lambda t: cv2.contourArea(t[0]))
                    else:
                        # Después: el más cercano a donde estaba la línea
                        max_line, cx, cy = min(candidatos, key=lambda t: abs(t[1] - self.ultimo_cx))

                    self.ultimo_cx = cx
                    error = cx - w // 2
                    cv2.drawContours(recorte, [max_line], -1, (0, 255, 0), 3, offset=(0, inicio_control))   # elegida en verde
                    cv2.circle(recorte, (cx, cy), 5, (0, 0, 255), -1)

                    errnorm = error / (w // 2)  # Normalizar el error entre -1 y 1
                    cmd = Twist()
                    cmd.linear.x = self.v_linea
                    giro = np.clip(-self.kp * errnorm, -self.max_giro, self.max_giro)
                    #if (izq > self.umbral_lado  / 2 or der > self.umbral_lado / 2) and aba > 2000:
                    #    giro = 0.0
                    #limita el giro a la velocidad angular máxima
                    cmd.angular.z = float(giro)
                    self.cmd_publisher.publish(cmd)

                else:
                    self.ultimo_cx = None
                    self.get_logger().warn('No se detectó ninguna línea')
                    self.cmd_publisher.publish(Twist())

        else:
            #Detenido en el poste: velocidad 0 y aviso al supervisor (una sola vez)
            self.cmd_publisher.publish(Twist())
            if not self.notificado:
                self.num_bandera += 1
                self.ultima_inspeccionada = self.id_bandera
                alerta = String()
                if self.id_bandera is not None:
                    alerta.data = f'Robot en punto de inspección #{self.id_bandera}'
                else:
                    alerta.data = f'Robot en punto de inspección (sin leer ArUco, parada #{self.num_bandera})'
                self.alerta_publisher.publish(alerta)
                self.get_logger().info(alerta.data)
                self.notificado = True

        cv2.line(recorte, (w // 2, 0), (w // 2, recorte.shape[0]), (255, 255, 0), 2)
        cv2.line(recorte, (0, inicio_control), (w, inicio_control), (255, 0, 255), 1)   #limite de la zona de control

        # #Muestra la imagen recortada y la máscara con la línea detectada
        # cv2.imshow('Recorte', recorte)
        # cv2.imshow('Mascara azul', morfoblue)
        # #cv2.imshow('Mascara Roja', morfored)
        # cv2.imshow('Camara', frame)
        # cv2.waitKey(1)

        #solo se mandan si alguien las ve
        if self.recorte_pub.get_subscription_count() > 0:
            self.recorte_pub.publish(self.bridgeObject.cv2_to_imgmsg(recorte, encoding='bgr8'))
        if self.mascara_pub.get_subscription_count() > 0:
            self.mascara_pub.publish(self.bridgeObject.cv2_to_imgmsg(morfoblue, encoding='mono8'))
        if self.camara_pub.get_subscription_count() > 0:
            self.camara_pub.publish(self.bridgeObject.cv2_to_imgmsg(frame, encoding='bgr8'))


def main(args=None):
    rclpy.init(args=args)
    node = LineDetectorNode()
    rclpy.spin(node)
    node.destroy_node()
    cv2.destroyAllWindows()
    rclpy.shutdown()


if __name__ == '__main__':
    main()