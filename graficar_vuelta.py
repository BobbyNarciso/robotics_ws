"""
Compara la localización del robot contra la posición real de Gazebo.

Uso (con el workspace y ROS cargados):
    python3 graficar_vuelta.py vuelta1

Lee la grabación (carpeta de ros2 bag) con estos tópicos:
    /ground_truth        posición real (Gazebo)
    /odom                solo ruedas
    /odometry/filtered   EKF (ruedas + IMU)

Genera:
    vuelta1_trayectorias.png   las tres trayectorias (x contra y)
    vuelta1_errores.png        error de posición y de orientación contra el tiempo
y escribe un resumen de errores en la terminal.
"""
import math
import os
import sys

import numpy as np
import yaml
import matplotlib.pyplot as plt

import rosbag2_py
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message

TOPICOS = {
    '/ground_truth': 'Real (Gazebo)',
    '/odom': 'Solo ruedas',
    '/odometry/filtered': 'EKF (ruedas + IMU)',
}
COLORES = {
    '/ground_truth': 'black',
    '/odom': 'tab:orange',
    '/odometry/filtered': 'tab:blue',
}


def yaw_de_quaternion(q):
    return math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z))


def leer_bag(carpeta):
    # El tipo de almacenamiento (mcap o sqlite3) viene en metadata.yaml
    with open(os.path.join(carpeta, 'metadata.yaml')) as f:
        meta = yaml.safe_load(f)
    storage_id = meta['rosbag2_bagfile_information']['storage_identifier']

    lector = rosbag2_py.SequentialReader()
    lector.open(rosbag2_py.StorageOptions(uri=carpeta, storage_id=storage_id),
                rosbag2_py.ConverterOptions('', ''))

    tipos = {t.name: t.type for t in lector.get_all_topics_and_types()}
    faltan = [t for t in TOPICOS if t not in tipos]
    if faltan:
        print(f'Ojo: la grabación no tiene {faltan}. Se grafica lo que haya.')

    datos = {t: {'t': [], 'x': [], 'y': [], 'yaw': []} for t in TOPICOS}
    while lector.has_next():
        topico, crudo, t_ns = lector.read_next()
        if topico not in TOPICOS:
            continue
        msg = deserialize_message(crudo, get_message(tipos[topico]))
        p = msg.pose.pose.position
        datos[topico]['t'].append(t_ns * 1e-9)
        datos[topico]['x'].append(p.x)
        datos[topico]['y'].append(p.y)
        datos[topico]['yaw'].append(yaw_de_quaternion(msg.pose.pose.orientation))

    for t in datos:
        for k in datos[t]:
            datos[t][k] = np.array(datos[t][k])
    return datos


def errores_contra_real(datos, topico):
    """Interpola la posición real en los tiempos de 'topico' y calcula los errores."""
    real, est = datos['/ground_truth'], datos[topico]
    if len(real['t']) < 2 or len(est['t']) == 0:
        return None
    t = est['t']
    xr = np.interp(t, real['t'], real['x'])
    yr = np.interp(t, real['t'], real['y'])
    yawr = np.interp(t, real['t'], np.unwrap(real['yaw']))
    e_pos = np.hypot(est['x'] - xr, est['y'] - yr)
    e_yaw = np.degrees(np.arctan2(np.sin(est['yaw'] - yawr), np.cos(est['yaw'] - yawr)))
    return t, e_pos, e_yaw


def main():
    if len(sys.argv) < 2:
        print('Uso: python3 graficar_vuelta.py <carpeta_de_la_grabacion>')
        sys.exit(1)
    carpeta = sys.argv[1].rstrip('/')
    nombre = os.path.basename(carpeta)
    datos = leer_bag(carpeta)
    t0 = min(d['t'][0] for d in datos.values() if len(d['t']) > 0)

    # ---------- Trayectorias ----------
    fig, ax = plt.subplots(figsize=(8, 7))
    for topico, etiqueta in TOPICOS.items():
        d = datos[topico]
        if len(d['x']) == 0:
            continue
        estilo = '-' if topico == '/ground_truth' else '--'
        ancho = 2.5 if topico == '/ground_truth' else 1.8
        ax.plot(d['x'], d['y'], estilo, color=COLORES[topico], lw=ancho, label=etiqueta)
        ax.plot(d['x'][-1], d['y'][-1], 'o', color=COLORES[topico], ms=7)
    ax.plot(0, 0, 'k^', ms=10, label='Inicio')
    ax.set_aspect('equal')
    ax.grid(alpha=0.3)
    ax.set_xlabel('x (m)')
    ax.set_ylabel('y (m)')
    ax.set_title(f'Trayectoria del robot: {nombre}  (círculo = posición final)')
    ax.legend()
    fig.savefig(f'{nombre}_trayectorias.png', dpi=130, bbox_inches='tight')

    # ---------- Errores ----------
    fig2, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 7), sharex=True)
    print(f'\nResumen de errores contra la posición real ({nombre}):')
    print(f'{"":22s} {"RMSE pos (m)":>13s} {"máx pos (m)":>12s} {"final pos (m)":>14s} {"máx yaw (°)":>12s}')
    for topico in ('/odom', '/odometry/filtered'):
        r = errores_contra_real(datos, topico)
        if r is None:
            continue
        t, e_pos, e_yaw = r
        ax1.plot(t - t0, e_pos, color=COLORES[topico], label=TOPICOS[topico])
        ax2.plot(t - t0, e_yaw, color=COLORES[topico], label=TOPICOS[topico])
        rmse = math.sqrt(np.mean(e_pos ** 2))
        print(f'{TOPICOS[topico]:22s} {rmse:13.3f} {e_pos.max():12.3f} {e_pos[-1]:14.3f} {np.abs(e_yaw).max():12.2f}')
    ax1.set_ylabel('Error de posición (m)')
    ax2.set_ylabel('Error de orientación (°)')
    ax2.set_xlabel('Tiempo (s)')
    for a in (ax1, ax2):
        a.grid(alpha=0.3)
        a.legend()
    ax1.set_title(f'Error contra la posición real: {nombre}')
    fig2.savefig(f'{nombre}_errores.png', dpi=130, bbox_inches='tight')

    print(f'\nGuardé {nombre}_trayectorias.png y {nombre}_errores.png')
    plt.show()


if __name__ == '__main__':
    main()