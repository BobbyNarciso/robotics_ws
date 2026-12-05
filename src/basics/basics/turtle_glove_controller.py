import rclpy
from rclpy.node import Node

from std_msgs.msg import Float32, UInt8
from geometry_msgs.msg import Vector3, Twist
from turtlesim.msg import Pose


class TurtleGloveController(Node):
    def __init__(self):
        super().__init__('turtle_glove_controller')

        # --- Embrague (flex) ---
        self.declare_parameter('umbral_on', 0.6)
        self.declare_parameter('umbral_off', 0.4)

        # --- Control (IMU) ---
        self.declare_parameter('kp_lin', 0.15)
        self.declare_parameter('kp_ang', 0.15)
        self.declare_parameter('deadzone', 5.0)
        self.declare_parameter('v_max', 5.0)
        self.declare_parameter('w_max', 5.0)
        self.declare_parameter('signo_pitch', 1.0)
        self.declare_parameter('signo_roll', 1.0)

        # --- Seguridad y háptico ---
        self.declare_parameter('timeout', 0.5)
        self.declare_parameter('margen_pared', 1.0)
        self.declare_parameter('efecto_on', 1)
        self.declare_parameter('efecto_off', 14)
        self.declare_parameter('efecto_pared', 47)

        # --- Leer parámetros ---
        nombres = ['umbral_on', 'umbral_off', 'kp_lin', 'kp_ang', 'deadzone',
                   'v_max', 'w_max', 'signo_pitch', 'signo_roll', 'timeout',
                   'margen_pared', 'efecto_on', 'efecto_off', 'efecto_pared']
        for nombre in nombres:
            setattr(self, nombre, self.get_parameter(nombre).value)

        # --- Estado ---
        self.flex = 0.0
        self.roll = 0.0
        self.pitch = 0.0
        self.t_flex = None
        self.t_ori = None
        self.pose = None

        self.enganchado = False
        self.roll_cero = 0.0
        self.pitch_cero = 0.0
        self.t_ultimo_buzz = self.get_clock().now()

        # --- Suscripciones ---
        self.sub_flex = self.create_subscription(Float32, '/glove/flex', self.flex_cb, 10)
        self.sub_ori = self.create_subscription(Vector3, '/glove/orientation', self.ori_cb, 10)
        self.sub_pose = self.create_subscription(Pose, '/turtle1/pose', self.pose_cb, 10)

        # --- Publishers ---
        self.pub_cmd = self.create_publisher(Twist, '/turtle1/cmd_vel', 10)
        self.pub_haptic = self.create_publisher(UInt8, '/glove/haptic', 10)

        # --- Timer de control (20 Hz) ---
        self.timer = self.create_timer(0.05, self.control_loop)

        self.get_logger().info('Controlador del guante iniciado')

    # ---------------- Callbacks ----------------
    def flex_cb(self, msg):
        self.flex = msg.data
        self.t_flex = self.get_clock().now()

    def ori_cb(self, msg):
        self.roll = msg.x
        self.pitch = msg.y
        self.t_ori = self.get_clock().now()

    def pose_cb(self, msg):
        self.pose = msg

    # ---------------- Mapeo ----------------
    def aplicar_zona_muerta_y_mapear(self, angulo, cero, kp, vel_max):
        error = angulo - cero
        if abs(error) < self.deadzone:
            return 0.0
        if error > 0:
            error -= self.deadzone
        else:
            error += self.deadzone
        vel = kp * error
        return max(-vel_max, min(vel_max, vel))

    # ---------------- Utilidades ----------------
    def detener(self):
        self.pub_cmd.publish(Twist())

    def vibrar(self, efecto):
        msg = UInt8()
        msg.data = int(efecto)
        self.pub_haptic.publish(msg)

    def segundos_desde(self, t, ahora):
        return (ahora - t).nanoseconds / 1e9

    # ---------------- Lazo de control ----------------
    def control_loop(self):
        ahora = self.get_clock().now()

        # 1. Watchdog
        sin_datos = (
            self.t_flex is None or self.t_ori is None or
            self.segundos_desde(self.t_flex, ahora) > self.timeout or
            self.segundos_desde(self.t_ori, ahora) > self.timeout
        )
        if sin_datos:
            if self.enganchado:
                self.enganchado = False
                self.get_logger().warn('Sin datos del guante: tortuga detenida')
            self.detener()
            return

        # 2. Embrague con histéresis
        if not self.enganchado and self.flex > self.umbral_on:
            self.enganchado = True
            self.roll_cero = self.roll
            self.pitch_cero = self.pitch
            self.vibrar(self.efecto_on)
            self.get_logger().info(
                f'ENGANCHADO (cero: roll={self.roll_cero:.1f}, pitch={self.pitch_cero:.1f})')

        elif self.enganchado and self.flex < self.umbral_off:
            self.enganchado = False
            self.vibrar(self.efecto_off)
            self.get_logger().info('SUELTO')

        # 3. Velocidad
        if self.enganchado:
            cmd = Twist()
            cmd.linear.x = self.signo_pitch * self.aplicar_zona_muerta_y_mapear(
                self.pitch, self.pitch_cero, self.kp_lin, self.v_max)
            cmd.angular.z = self.signo_roll * self.aplicar_zona_muerta_y_mapear(
                self.roll, self.roll_cero, self.kp_ang, self.w_max)
            self.pub_cmd.publish(cmd)
            self.revisar_paredes(ahora)
        else:
            self.detener()

    # ---------------- Paredes ----------------
    def revisar_paredes(self, ahora):
        if self.pose is None:
            return
        lado = 11.09
        x, y = self.pose.x, self.pose.y
        distancia = min(x, y, lado - x, lado - y)

        if distancia < self.margen_pared:
            if self.segundos_desde(self.t_ultimo_buzz, ahora) > 0.5:
                self.vibrar(self.efecto_pared)
                self.t_ultimo_buzz = ahora


def main(args=None):
    rclpy.init(args=args)
    node = TurtleGloveController()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.detener()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
