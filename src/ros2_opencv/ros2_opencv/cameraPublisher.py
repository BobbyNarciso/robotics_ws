import cv2

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
from sensor_msgs.msg import CompressedImage

class PublisherNodeClass(Node):

    def __init__(self):
        super().__init__('publisher_node')
        self.cameraDeviceNumber = '/dev/v4l/by-id/usb-046d_HD_Pro_Webcam_C920-video-index0'
        self.camera = cv2.VideoCapture(self.cameraDeviceNumber)
        # Conversión de imágenes de OpenCV a ROS 2
        self.bridgeObject = CvBridge()
        self.topicNameFrames = 'topic_camera_image'
        self.queueSize = 20
        self.publisher = self.create_publisher(Image, self.topicNameFrames, self.queueSize)
        self.periodCommunication = 0.1  # 10 Hz
        self.timer = self.create_timer(self.periodCommunication, self.timer_callbackFunction)
        self.i = 0
        self.pub_comprimida = self.create_publisher(CompressedImage, '/camera/image_raw/compressed', 1)

    def timer_callbackFunction(self):
        success, frame = self.camera.read()
        if success:
            #frame = cv2.resize(frame, (640, 480), interpolation=cv2.INTER_AREA)   #solo si la camara entrega otro tamaño
            ROS2ImageMessage = self.bridgeObject.cv2_to_imgmsg(frame, encoding='bgr8')
            ROS2ImageMessage.header.stamp = self.get_clock().now().to_msg()
            ROS2ImageMessage.header.frame_id = 'camera_link'
            self.publisher.publish(ROS2ImageMessage)

            ok, jpg = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
            if ok:
                msg_c = CompressedImage()
                msg_c.header = ROS2ImageMessage.header
                msg_c.format = 'jpeg'
                msg_c.data = jpg.tobytes()
                self.pub_comprimida.publish(msg_c)
            #self.get_logger().info('Publishing image number %d' % self.i)
            self.i += 1
        else:
            self.get_logger().warn('No se pudo leer frame de la cámara')


def main(args=None):
    rclpy.init(args=args)
    publisherObject = PublisherNodeClass()
    rclpy.spin(publisherObject)
    publisherObject.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
