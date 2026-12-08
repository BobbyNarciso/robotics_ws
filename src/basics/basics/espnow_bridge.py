import serial
import rclpy
from rclpy.node import Node

from std_msgs.msg import Float32, UInt8
from geometry_msgs.msg import Vector3


class EspNowBridge(Node):
    def __init__(self):
        super().__init__('espnow_bridge')

        self.declare_parameter('port', '/dev/ttyUSB0')
        self.declare_parameter('baud', 115200)
        self.declare_parameter('flex1_recto', 1750)
        self.declare_parameter('flex1_doblado', 2700)
        self.declare_parameter('flex2_recto', 2750)
        self.declare_parameter('flex2_doblado', 3400)
        self.declare_parameter('timeout_enlace', 1.0)

        port = self.get_parameter('port').value
        baud = self.get_parameter('baud').value
        self.flex1_recto = self.get_parameter('flex1_recto').value
        self.flex1_doblado = self.get_parameter('flex1_doblado').value
        self.flex2_recto = self.get_parameter('flex2_recto').value
        self.flex2_doblado = self.get_parameter('flex2_doblado').value
        self.timeout_enlace = self.get_parameter('timeout_enlace').value

        self.ser = serial.Serial(port, baud, timeout=0)
        self.ser.reset_input_buffer()
        self.buffer = ''
        self.primera_linea = True

        self.t_ultimo = None
        self.enlace_ok = False

        self.get_logger().info(f'Conectado al coche en {port} @ {baud}')

        self.pub_flex1 = self.create_publisher(Float32, '/glove/flex1', 10)
        self.pub_flex2 = self.create_publisher(Float32, '/glove/flex2', 10)
        self.pub_ori = self.create_publisher(Vector3, '/glove/orientation', 10)
        self.sub_haptic = self.create_subscription(UInt8, '/glove/haptic', self.haptic_cb, 10)
        self.timer = self.create_timer(0.01, self.leer_serial)
        self.timer_enlace = self.create_timer(0.5, self.revisar_enlace)

    def normalizar(self, raw, recto, doblado):
        valor = (raw - recto) / (doblado - recto)
        return max(0.0, min(1.0, valor))

    def haptic_cb(self, msg):
        comando = f'H{msg.data}\n'
        self.ser.write(comando.encode())

    def revisar_enlace(self):
        ahora = self.get_clock().now()
        vivo = self.t_ultimo is not None and \
            (ahora - self.t_ultimo).nanoseconds / 1e9 < self.timeout_enlace
        if vivo and not self.enlace_ok:
            self.get_logger().info('Enlace con el guante OK')
        elif not vivo and self.enlace_ok:
            self.get_logger().warn('Se perdió el enlace con el guante')
        self.enlace_ok = vivo

    def leer_serial(self):
        if self.ser.in_waiting > 0:
            datos = self.ser.read(self.ser.in_waiting).decode(errors='ignore')
            self.buffer += datos

        while '\n' in self.buffer:
            linea, self.buffer = self.buffer.split('\n', 1)
            linea = linea.strip()

            if not linea:
                continue

            if self.primera_linea:
                self.primera_linea = False
                continue

            if linea.startswith('#'):
                self.get_logger().info(f'Coche: {linea}')
                continue

            if not linea.startswith('G,'):
                continue

            partes = linea[2:].split(',')
            if len(partes) != 4:
                self.get_logger().warn(f'Línea inválida: {linea}')
                continue

            try:
                flex1_raw = int(partes[0])
                flex2_raw = int(partes[1])
                roll = float(partes[2])
                pitch = float(partes[3])
            except ValueError:
                self.get_logger().warn(f'No se pudo convertir: {linea}')
                continue

            if not (0 <= flex1_raw <= 4095 and 0 <= flex2_raw <= 4095):
                continue

            self.t_ultimo = self.get_clock().now()

            msg_flex1 = Float32()
            msg_flex1.data = self.normalizar(flex1_raw, self.flex1_recto, self.flex1_doblado)
            self.pub_flex1.publish(msg_flex1)

            msg_flex2 = Float32()
            msg_flex2.data = self.normalizar(flex2_raw, self.flex2_recto, self.flex2_doblado)
            self.pub_flex2.publish(msg_flex2)

            msg_ori = Vector3()
            msg_ori.x = roll
            msg_ori.y = pitch
            msg_ori.z = 0.0
            self.pub_ori.publish(msg_ori)


def main(args=None):
    rclpy.init(args=args)
    node = EspNowBridge()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.ser.close()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()