import rclpy

from rclpy.node import Node
from geometry_msgs.msg import Twist
from std_msgs.msg import Bool


class SelectorCmdVelNode(Node):
    """
    Decide quien mueve al robot:
      - modo_remoto = False -> pasa /cmd_vel_auto (seguidor de linea) a /cmd_vel
      - modo_remoto = True  -> pasa /cmd_vel_joy (control) a /cmd_vel
    Si en modo remoto el control deja de mandar mensajes, publica velocidad 0 (seguridad).
    """

    def __init__(self):
        super().__init__('selector_cmd_vel')

        self.modo_remoto = False
        self.t_ultimo_joy = None
        self.timeout_joy = 0.5   #segundos sin control antes de frenar

        self.auto_sub = self.create_subscription(Twist, '/cmd_vel_auto', self.auto_callback, 10)
        self.joy_sub = self.create_subscription(Twist, '/cmd_vel_joy', self.joy_callback, 10)
        self.modo_sub = self.create_subscription(Bool, '/inspeccion/modo_remoto', self.modo_callback, 10)

        self.cmd_publisher = self.create_publisher(Twist, '/cmd_vel', 10)
        self.timer = self.create_timer(0.05, self.seguridad_callback)

    def auto_callback(self, msg):
        if not self.modo_remoto:
            self.cmd_publisher.publish(msg)

    def joy_callback(self, msg):
        self.t_ultimo_joy = self.get_clock().now()
        if self.modo_remoto:
            self.cmd_publisher.publish(msg)

    def modo_callback(self, msg):
        if msg.data != self.modo_remoto:
            self.modo_remoto = msg.data
            self.cmd_publisher.publish(Twist())   #frenar al cambiar de modo
            if self.modo_remoto:
                self.get_logger().info('Control remoto ACTIVADO')
            else:
                self.get_logger().info('Control remoto desactivado, vuelve el seguidor')

    def seguridad_callback(self):
        if not self.modo_remoto:
            return
        sin_joy = self.t_ultimo_joy is None or \
            (self.get_clock().now() - self.t_ultimo_joy).nanoseconds / 1e9 > self.timeout_joy
        if sin_joy:
            self.cmd_publisher.publish(Twist())


def main(args=None):
    rclpy.init(args=args)
    nodo = SelectorCmdVelNode()
    rclpy.spin(nodo)
    nodo.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()