import os

import cv2
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge


class SubscriberNodeClass(Node):

    def __init__(self):
        super().__init__('subscriber_node')
        self.bridgeObject = CvBridge()
        self.topicNameFrames = 'topic_camera_image'
        self.queueSize = 20
        self.subscription = self.create_subscription(
            Image,
            self.topicNameFrames,
            self.listener_callbackFunction,
            self.queueSize)
        self.subscription  # evita warning de variable sin usar

        # Carpeta donde se guardan los frames
        self.saveFolder = os.path.expanduser('~/frames_camara')
        os.makedirs(self.saveFolder, exist_ok=True)
        self.i = 0

    def listener_callbackFunction(self, imageMessage):
        self.get_logger().info('Recibida imagen %d' % self.i)
        frame = self.bridgeObject.imgmsg_to_cv2(imageMessage, desired_encoding='bgr8')

        cv2.imshow('Camara', frame)
        cv2.waitKey(1)

        # Guardar cada frame como imagen
        filename = os.path.join(self.saveFolder, 'frame_%05d.jpg' % self.i)
        cv2.imwrite(filename, frame)
        self.i += 1


def main(args=None):
    rclpy.init(args=args)
    subscriberObject = SubscriberNodeClass()
    rclpy.spin(subscriberObject)
    subscriberObject.destroy_node()
    cv2.destroyAllWindows()
    rclpy.shutdown()


if __name__ == '__main__':
    main()