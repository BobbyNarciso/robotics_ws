import rclpy
from rclpy.node import Node

from std_msgs.msg import Float32, UInt8, Bool, String
from geometry_msgs.msg import Vector3, Twist

PARO = 'PARO'
AVANZAR = 'AVANZAR'
GIRO = 'GIRO'


class GloveTeleop(Node):
    def __init__(self):
        super().__init__('glove_teleop')

        # --- Flex ---
        self.declare_parameter('umbral_on', 0.5)
        self.declare_parameter('umbral_off', 0.3)
        self.declare_parameter('alpha_flex', 0.3)

        # --- Movimiento ---
        self.declare_parameter('v_avance', 0.10)
        self.declare_parameter('kp_ang', 0.08)
        self.declare_parameter('w_max', 1.0)
        self.declare_parameter('kp_giro', 0.05)
        self.declare_parameter('w_giro_max', 1.0)
        self.declare_parameter('deadzone', 5.0)
        self.declare_parameter('giro_on', 15.0)
        self.declare_parameter('giro_off', 10.0)
        self.declare_parameter('separacion', 0.174)
        self.declare_parameter('signo_roll', 1.0)

        # --- Seguridad ---
        self.declare_parameter('timeout', 0.5)

        # --- Háptico ---
        self.declare_parameter('efecto_armado', 1)
        self.declare_parameter('efecto_paro', 14)
        self.declare_parameter('efecto_giro', 10)
        self.declare_parameter('efecto_avanzar', 0)
        self.declare_parameter('efecto_bandera', 47)
        self.declare_parameter('efecto_remoto', 1)

        nombres = ['umbral_on', 'umbral_off', 'alpha_flex',
                   'v_avance', 'kp_ang', 'w_max', 'kp_giro', 'w_giro_max',
                   'deadzone', 'giro_on', 'giro_off', 'separacion', 'signo_roll',
                   'timeout',
                   'efecto_armado', 'efecto_paro', 'efecto_giro',
                   'efecto_avanzar', 'efecto_bandera', 'efecto_remoto']
        for nombre in nombres:
            setattr(self, nombre, self.get_parameter(nombre).value)

        # --- Estado ---
        self.flex1 = 0.0
        self.roll = 0.0
        self.t_flex1 = None
        self.t_ori = None

        self.dedo1 = False
        self.modo = PARO
        self.armado = False
        self.roll_cero = 0.0
        self.modo_remoto = False

        # --- Suscripciones ---
        self.sub_flex1 = self.create_subscription(Float32, '/glove/flex1', self.flex1_cb, 10)
        self.sub_ori = self.create_subscription(Vector3, '/glove/orientation', self.ori_cb, 10)
        self.sub_alerta = self.create_subscription(String, '/inspeccion/alerta', self.alerta_cb, 10)
        self.sub_remoto = self.create_subscription(Bool, '/inspeccion/modo_remoto', self.remoto_cb, 10)

        # --- Publishers ---
        self.pub_cmd = self.create_publisher(Twist, '/cmd_vel_joy', 10)
        self.pub_haptic = self.create_publisher(UInt8, '/glove/haptic', 10)

        # --- Timer de control (20 Hz) ---
        self.timer = self.create_timer(0.05, self.control_loop)

        self.get_logger().info('Teleoperación con guante iniciada (DESARMADO)')

    # ---------------- Callbacks ----------------
    def flex1_cb(self, msg):
        self.flex1 = (1 - self.alpha_flex) * self.flex1 + self.alpha_flex * msg.data
        self.t_flex1 = self.get_clock().now()

    def ori_cb(self, msg):
        self.roll = msg.x
        self.t_ori = self.get_clock().now()

    def alerta_cb(self, msg):
        self.vibrar(self.efecto_bandera)
        self.get_logger().info(f'Alerta: {msg.data}')

    def remoto_cb(self, msg):
        if msg.data and not self.modo_remoto:
            self.armado = False
            self.modo = PARO
            self.vibrar(self.efecto_remoto)
            self.get_logger().info('Modo remoto: dobla el dedo para armar')
        elif not msg.data and self.modo_remoto:
            self.armado = False
            self.modo = PARO
            self.get_logger().info('Modo automático: guante desarmado')
        self.modo_remoto = msg.data

    # ---------------- Utilidades ----------------
    def mapear(self, error, kp, vel_max, zona):
        if abs(error) < zona:
            return 0.0
        if error > 0:
            error -= zona
        else:
            error += zona
        vel = kp * error
        return max(-vel_max, min(vel_max, vel))

    def vibrar(self, efecto):
        if efecto <= 0:
            return
        msg = UInt8()
        msg.data = int(efecto)
        self.pub_haptic.publish(msg)

    def detener(self):
        self.pub_cmd.publish(Twist())

    def segundos_desde(self, t, ahora):
        return (ahora - t).nanoseconds / 1e9

    # ---------------- Lazo de control ----------------
    def control_loop(self):
        ahora = self.get_clock().now()

        # 1. Watchdog
        tiempos = [self.t_flex1, self.t_ori]
        sin_datos = any(t is None for t in tiempos) or \
            any(self.segundos_desde(t, ahora) > self.timeout for t in tiempos)
        if sin_datos:
            if self.armado:
                self.get_logger().warn('Sin datos del guante: robot detenido y desarmado')
            self.armado = False
            self.modo = PARO
            self.detener()
            return

        # 2. Dedo con histéresis
        if self.dedo1:
            self.dedo1 = self.flex1 > self.umbral_off
        else:
            self.dedo1 = self.flex1 > self.umbral_on

        # 3. Armado: doblar el dedo una vez
        if not self.armado:
            if self.dedo1:
                self.armado = True
                self.modo = PARO
                self.roll_cero = self.roll
                self.vibrar(self.efecto_armado)
                self.get_logger().info(
                    f'ARMADO (roll_cero={self.roll_cero:.1f}): suelta el dedo para avanzar')
            self.detener()
            return

        # 4. Elegir modo
        error_roll = self.roll - self.roll_cero
        if not self.dedo1:
            nuevo = AVANZAR
        elif self.modo == GIRO:
            nuevo = GIRO if abs(error_roll) > self.giro_off else PARO
        else:
            nuevo = GIRO if abs(error_roll) > self.giro_on else PARO

        if nuevo != self.modo:
            self.modo = nuevo
            if nuevo == PARO:
                self.vibrar(self.efecto_paro)
            elif nuevo == GIRO:
                self.vibrar(self.efecto_giro)
            else:
                self.vibrar(self.efecto_avanzar)
            self.get_logger().info(f'Modo: {nuevo}')

        # 5. Velocidad según el modo
        cmd = Twist()
        if self.modo == AVANZAR:
            # limite para que la rueda de adentro nunca vaya en reversa
            w_lim = min(self.w_max, 2.0 * self.v_avance / self.separacion)
            cmd.linear.x = self.v_avance
            cmd.angular.z = self.signo_roll * self.mapear(
                error_roll, self.kp_ang, w_lim, self.deadzone)
        elif self.modo == GIRO:
            cmd.angular.z = self.signo_roll * self.mapear(
                error_roll, self.kp_giro, self.w_giro_max, self.giro_off)
        self.pub_cmd.publish(cmd)


def main(args=None):
    rclpy.init(args=args)
    node = GloveTeleop()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            node.detener()
        except Exception:
            pass
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()