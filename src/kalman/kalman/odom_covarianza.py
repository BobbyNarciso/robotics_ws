from rclpy.node import Node
from nav_msgs.msg import Odometry
import rclpy


class OdomCovarianzaNode(Node):

    def __init__(self):
        super().__init__('odom_covarianza')

        #Odometria original de GAzebo (sin covarianza)
        self.odomTopicName = '/odom'
        self.odomSubscriber = self.create_subscription(Odometry, self.odomTopicName, self.cov_callbackFunction, 10)

        #Odometria con covarianza
        self.covindTopicName = '/odom_cov'
        self.covindPublisher = self.create_publisher(Odometry, self.covindTopicName, 10)

        #Varianzas (desviacion estandar al cuadrado)
        self.var_x = 0.0004  # Varianza en x
        self.var_y = 0.0025  # Varianza en y

        self.var_vy = 0.0001     #el robot diferencial no se mueve de lado


    def cov_callbackFunction(self, msg):
        msg.twist.covariance[0] = self.var_x  # Varianza en x
        msg.twist.covariance[35] = self.var_y  # Varianza en y
        self.covindPublisher.publish(msg)
        msg.twist.covariance[7] = self.var_vy      #vy


def main(args=None):
    rclpy.init(args=args)
    nodo = OdomCovarianzaNode()
    rclpy.spin(nodo)
    nodo.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()