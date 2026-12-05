import threading

import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool, Empty, String


class SupervisorNode(Node):

    def __init__(self):
        super().__init__('supervisor')
        self.alerta_sub = self.create_subscription(String, '/inspeccion/alerta', self.alerta_callback, 10)
        self.continuar_pub = self.create_publisher(Empty, '/inspeccion/continuar', 10)
        self.remoto_pub = self.create_publisher(Bool, '/inspeccion/modo_remoto', 10)
        self.alerta_pendiente = threading.Event()

    def alerta_callback(self, msg):
        print(f'\n {msg.data}')
        self.alerta_pendiente.set()

    def modo_remoto(self, activo):
        self.remoto_pub.publish(Bool(data=activo))

    def continuar(self):
        self.continuar_pub.publish(Empty())
        print('Orden enviada: continuar la ruta.')
        self.alerta_pendiente.clear()

    def preguntar(self):
        while rclpy.ok():
            self.alerta_pendiente.wait()
            opcion = input('¿Qué hacer?  [r] control remoto   [c] continuar ruta: ').strip().lower()

            if opcion == 'r':
                self.modo_remoto(True)
                print('Control remoto ACTIVO. Mueve el robot con el control (mantén el botón de habilitar).')
                input('Presiona Enter cuando termines la inspección...')
                self.modo_remoto(False)
                print('Control remoto desactivado.')
                while rclpy.ok():
                    respuesta = input('¿Continuar con la ruta? (s/n): ').strip().lower()
                    if respuesta == 's':
                        self.continuar()
                        break
                    print('El robot se queda detenido.')

            elif opcion == 'c':
                self.continuar()

            else:
                print('Opción no válida. Escribe r o c.')


def main(args=None):
    rclpy.init(args=args)
    node = SupervisorNode()
    hilo = threading.Thread(target=node.preguntar, daemon=True)
    hilo.start()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()