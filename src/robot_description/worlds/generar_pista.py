"""
Generador de la pista de prueba para el seguidor de línea (Gazebo).

Uso:
    python3 generar_pista.py        -> escribe pista.sdf en la misma carpeta

Funciones para armar la ruta:
  recta(L)            avanza L metros en línea recta
  curva(grados, R)    vuelta REDONDA (positivo = izquierda, negativo = derecha) con radio R
  esquina(grados)     vuelta en ESQUINA (rincón en ángulo, sin redondear)
  bandera()           cuadro rojo con un marcador ArUco encima (punto de inspección).
                      La primera bandera lleva el ArUco 1, la segunda el 2, etc.
                      Las imágenes están en worlds/aruco/aruco_N.png

dejar al menos ~0.9 m de recta despues de cada bandera
"""
import math
import os

# ---------------------------------------------------------------- ajustes
ANCHO_CINTA = 0.04
GROSOR = 0.002
COLOR_CINTA = (0.0, 0.3, 0.8)
COLOR_BANDERA = (0.85, 0.05, 0.05)
TAM_BANDERA = 0.14          # cuadro rojo
TAM_ARUCO = 0.10            # marcador ArUco encima (deja un borde rojo de 2 cm)
# Ruta de las imágenes de los marcadores. 'model://robot_description/...' apunta a
# install/share/robot_description/... gracias al GZ_SIM_RESOURCE_PATH del launch.
RUTA_ARUCO = 'model://robot_description/worlds/aruco/aruco_{}.png'
COLOR_PISO = (0.85, 0.85, 0.85)
TRAMOS_POR_CURVA = 9
INICIO = (-0.15, 0.0, 0.0)   # x, y, yaw inicial (el robot aparece en 0,0 mirando a +x)

#Puntos de inspeccion
Bandera_poste = True
Lado_poste = 0.18 #Izquierda de la liena
Alto_placa = 0.15 #m del piso al centro del marcador ArUco
Tam_placa = 0.14 #Placa roja de 14 cm de lado
Rad_poste = 0.008
#Por si el ArUco se ve en espejo 
Aruco_espejo = False
Ruta_espejo = 'model://robot_description/worlds/aruco/aruco_espejo_{}.png'
#Posicionamineto de el robot al inicio de la pista
x, y, yaw = INICIO
tramos = []
banderas = []


def recta(largo):
    global x, y
    cx = x + math.cos(yaw) * largo / 2
    cy = y + math.sin(yaw) * largo / 2
    # se alarga medio ancho de cinta en cada punta para que las esquinas queden cerradas
    tramos.append((cx, cy, yaw, largo + ANCHO_CINTA))
    x += math.cos(yaw) * largo
    y += math.sin(yaw) * largo


def curva(grados, radio):
    global yaw
    n = TRAMOS_POR_CURVA
    paso = math.radians(grados) / n
    largo = 2 * radio * math.sin(abs(paso) / 2)
    for _ in range(n):
        yaw += paso / 2
        recta(largo)
        yaw += paso / 2


def esquina(grados):
    global yaw
    yaw += math.radians(grados)


def bandera(maquina=None):
    """Bandera roja con ArUco. 'maquina' pone una maquina a la derecha de la linea
    (afuera del circuito): 'tanque', 'tablero', 'motor' o 'tuberia'."""
    banderas.append((x, y, yaw, maquina))


# ---------------------------------------------------------------- Pista (circuito cerrado)
# Lado de abajo (hacia +x)
recta(1.6); bandera('motor_hyk'); recta(1.0)
esquina(90)                      # rincón a la izquierda
# Lado derecho (hacia +y)
recta(0.8); bandera('cnc'); recta(0.4)
curva(90, 0.5)                   # vuelta redonda a la izquierda
# Lado de arriba (hacia -x) con un zigzag de rincones
recta(0.4)
esquina(-90)                     # rincón a la derecha
recta(0.5)
esquina(90)                      # rincón a la izquierda
recta(0.8); bandera('tanque'); recta(0.5)
curva(90, 0.4)                   # vuelta redonda a la izquierda
# Lado izquierdo (hacia -y)
recta(0.9); bandera('codo'); recta(1.2)
esquina(90)                      # rincón a la izquierda, cierra el circuito hacia +x

# ---------------------------------------------------------------- escribir SDF
def marcador(nombre, cx, cy, yaw_, tam, id_, z):
    textura = RUTA_ARUCO.format(id_)
    return f'''    <model name="{nombre}">
      <static>true</static>
      <pose>{cx:.4f} {cy:.4f} {z:.4f} 0 0 {yaw_:.4f}</pose>
      <link name="link">
        <visual name="visual">
          <geometry><box><size>{tam:.4f} {tam:.4f} {GROSOR}</size></box></geometry>
          <material>
            <ambient>1 1 1 1</ambient>
            <diffuse>1 1 1 1</diffuse>
            <specular>0 0 0 1</specular>
            <pbr>
              <metal>
                <albedo_map>{textura}</albedo_map>
                <roughness>1.0</roughness>
                <metalness>0.0</metalness>
              </metal>
            </pbr>
          </material>
        </visual>
      </link>
    </model>
'''


def caja(nombre, cx, cy, yaw_, sx, sy, rgb, z):
    r, g, b = rgb
    return f'''    <model name="{nombre}">
      <static>true</static>
      <pose>{cx:.4f} {cy:.4f} {z:.4f} 0 0 {yaw_:.4f}</pose>
      <link name="link">
        <visual name="visual">
          <geometry><box><size>{sx:.4f} {sy:.4f} {GROSOR}</size></box></geometry>
          <material>
            <ambient>{r} {g} {b} 1</ambient>
            <diffuse>{r} {g} {b} 1</diffuse>
          </material>
        </visual>
      </link>
    </model>
'''


# ---------------------------------------------------------------- maquinas y utileria
# Colores sin azul ni rojo para no confundir al seguidor de linea ni a la bandera
GRIS = (0.55, 0.56, 0.58)
GRIS_OSCURO = (0.25, 0.26, 0.28)
VERDE = (0.25, 0.50, 0.32)
AMARILLO = (0.90, 0.78, 0.10)
BLANCO = (0.92, 0.92, 0.92)
NEGRO = (0.08, 0.08, 0.08)
DIST_MAQUINA = 0.40   # m del centro de la linea al centro de la maquina (hacia afuera)


def _caja(sx, sy, sz):
    return f'<box><size>{sx} {sy} {sz}</size></box>'


def _cil(r, l):
    return f'<cylinder><radius>{r}</radius><length>{l}</length></cylinder>'


def _parte(nombre, geom, pose, rgb, colision=True):
    r, g, b = rgb
    px, py, pz, rr, pp, yy = pose
    pose_txt = f'{px} {py} {pz} {rr} {pp} {yy}'
    col = f"""
        <collision name="{nombre}_col">
          <pose>{pose_txt}</pose>
          <geometry>{geom}</geometry>
        </collision>""" if colision else ''
    return f"""
        <visual name="{nombre}">
          <pose>{pose_txt}</pose>
          <geometry>{geom}</geometry>
          <material><ambient>{r} {g} {b} 1</ambient><diffuse>{r} {g} {b} 1</diffuse></material>
        </visual>{col}"""


H = 1.5708  # 90 grados

#Si se quiere hacer una maquina desde cero (mejor intala el stl daniel)
def partes_maquina(tipo):
    """Partes en coordenadas locales: x a lo largo de la linea, +y hacia la linea."""
    if tipo == 'tanque':
        return ''.join([
            _parte('cuerpo', _cil(0.12, 0.30), (0, 0, 0.15, 0, 0, 0), VERDE),
            _parte('tapa', '<sphere><radius>0.12</radius></sphere>', (0, 0, 0.30, 0, 0, 0), VERDE),
            _parte('tubo', _cil(0.02, 0.22), (0, 0.16, 0.10, H, 0, 0), GRIS),
            _parte('valvula', _cil(0.035, 0.015), (0, 0.24, 0.10, H, 0, 0), AMARILLO),
            _parte('manometro', _cil(0.03, 0.01), (0, 0.12, 0.22, H, 0, 0), BLANCO, False),
        ])
    if tipo == 'tablero':
        return ''.join([
            _parte('gabinete', _caja(0.30, 0.10, 0.36), (0, 0, 0.18, 0, 0, 0), GRIS),
            _parte('puerta', _caja(0.26, 0.01, 0.30), (0, 0.055, 0.19, 0, 0, 0), GRIS_OSCURO, False),
            _parte('franja', _caja(0.26, 0.012, 0.03), (0, 0.06, 0.31, 0, 0, 0), AMARILLO, False),
            _parte('foco_verde', _cil(0.015, 0.01), (-0.07, 0.065, 0.26, H, 0, 0), VERDE, False),
            _parte('foco_blanco', _cil(0.015, 0.01), (0.07, 0.065, 0.26, H, 0, 0), BLANCO, False),
            _parte('manija', _caja(0.015, 0.02, 0.06), (0.10, 0.07, 0.18, 0, 0, 0), NEGRO, False),
        ])
    if tipo == 'motor':
        return ''.join([
            _parte('base', _caja(0.34, 0.20, 0.04), (0, 0, 0.02, 0, 0, 0), GRIS_OSCURO),
            _parte('motor', _cil(0.08, 0.20), (-0.06, 0, 0.12, 0, H, 0), VERDE),
            _parte('ventilador', _cil(0.07, 0.03), (-0.175, 0, 0.12, 0, H, 0), GRIS_OSCURO),
            _parte('flecha', _cil(0.015, 0.06), (0.07, 0, 0.12, 0, H, 0), GRIS),
            _parte('bomba', _caja(0.08, 0.12, 0.14), (0.13, 0, 0.11, 0, 0, 0), AMARILLO),
            _parte('caja_conexion', _caja(0.06, 0.04, 0.05), (-0.06, 0.09, 0.15, 0, 0, 0), GRIS, False),
        ])
    if tipo == 'tuberia':
        return ''.join([
            _parte('poste_1', _cil(0.02, 0.22), (-0.25, 0, 0.11, 0, 0, 0), GRIS_OSCURO),
            _parte('poste_2', _cil(0.02, 0.22), (0.25, 0, 0.11, 0, 0, 0), GRIS_OSCURO),
            _parte('tubo', _cil(0.035, 0.70), (0, 0, 0.22, 0, H, 0), BLANCO),
            _parte('brida_1', _cil(0.05, 0.02), (-0.10, 0, 0.22, 0, H, 0), GRIS),
            _parte('brida_2', _cil(0.05, 0.02), (0.10, 0, 0.22, 0, H, 0), GRIS),
            _parte('valvula', _caja(0.08, 0.08, 0.08), (0, 0, 0.22, 0, 0, 0), GRIS),
            _parte('volante', _cil(0.05, 0.012), (0, 0, 0.30, 0, 0, 0), AMARILLO),
            _parte('manometro', _cil(0.03, 0.01), (0.10, 0.04, 0.29, H, 0, 0), BLANCO, False),
        ])
    raise ValueError(f'Maquina desconocida: {tipo}')

def poste(nombre, bx, by, yaw_, id_):
    """Poste con placa roja y ArUco, de frente al robot que llega. bx,by,yaw_ = coordenadas de la linea"""
    # A la izquierda de la linea = hacia adentro del circuito (la pista va en sentido antihorario)
    px = bx - math.sin(yaw_) * Lado_poste
    py = by + math.cos(yaw_) * Lado_poste
    textura = (Ruta_espejo if Aruco_espejo else RUTA_ARUCO).format(id_)
    rr, rg, rb = COLOR_BANDERA
    alto_poste = Alto_placa + Tam_placa / 2
    return f'''    <model name="{nombre}">
      <static>true</static>
      <pose>{px:.4f} {py:.4f} 0 0 0 {yaw_:.4f}</pose>
      <link name="link">
        <visual name="poste">
          <pose>0.005 0 {alto_poste / 2:.4f} 0 0 0</pose>
          <geometry><cylinder><radius>{Rad_poste}</radius><length>{alto_poste:.4f}</length></cylinder></geometry>
          <material><ambient>{GRIS[0]} {GRIS[1]} {GRIS[2]} 1</ambient><diffuse>{GRIS[0]} {GRIS[1]} {GRIS[2]} 1</diffuse></material>
        </visual>
        <collision name="poste_col">
          <pose>0.005 0 {alto_poste / 2:.4f} 0 0 0</pose>
          <geometry><cylinder><radius>{Rad_poste}</radius><length>{alto_poste:.4f}</length></cylinder></geometry>
        </collision>
        <visual name="placa_roja">
          <pose>0 0 {Alto_placa} 0 0 0</pose>
          <geometry><box><size>0.004 {Tam_placa} {Tam_placa}</size></box></geometry>
          <material><ambient>{rr} {rg} {rb} 1</ambient><diffuse>{rr} {rg} {rb} 1</diffuse></material>
        </visual>
        <visual name="aruco">
          <pose>-0.0025 0 {Alto_placa} 0 0 0</pose>
          <geometry><box><size>0.001 {TAM_ARUCO} {TAM_ARUCO}</size></box></geometry>
          <material>
            <ambient>1 1 1 1</ambient>
            <diffuse>1 1 1 1</diffuse>
            <specular>0 0 0 1</specular>
            <pbr>
              <metal>
                <albedo_map>{textura}</albedo_map>
                <roughness>1.0</roughness>
                <metalness>0.0</metalness>
              </metal>
            </pbr>
          </material>
        </visual>
      </link>
    </model>
'''

# ---------------------------------------------------------------- maquinas de STL (GrabCAD)
# Cargar los .stl en worlds/Utileria/ y agregar una entrada por maquina si se quiere añadir otro.
#   archivo: nombre del .stl
#   escala:  0.001 si el STL esta en mm; ajustar para que mida ~0.30-0.40 m de alto
#   pose:    (x, y, z, roll, pitch, yaw) para centrar, subir al piso y girar
#   color:   RGB de 0 a 1 (nada de azul ni rojo)
#   caja:    (largo, ancho, alto) en m de la caja de colision
maq_rut = 'model://robot_description/worlds/Utileria/{}'
maq_stl = {
    # Valores sacados con medir_el stl (centrada y apoyada en el piso)
    'motor_hyk': {'archivo': 'motor_hyk.stl', 'escala': 0.0012308,          # 0.40 m de largo
                  'pose': (-0.2000, -0.0585, 0.0, 0, 0, 0), 'color': VERDE,
                  'caja': (0.40, 0.12, 0.20)},
    'cnc':       {'archivo': 'cnc.stl', 'escala': 0.000649,              # 0.40 m de alto
                  'pose': (0.1290, -0.1797, 0.0812, 0, 0, 0), 'color': GRIS,
                  'caja': (0.33, 0.32, 0.40)},
    'codo':      {'archivo': 'pieza87.stl', 'escala': 0.00139,           # 0.30 m de largo
                  'pose': (-0.1500, -0.1376, 0.0, 0, 0, 0), 'color': BLANCO,
                  'caja': (0.30, 0.28, 0.24)},
}


def partes_stl(tipo):
    m = maq_stl[tipo]
    r, g, b = m['color']
    px, py, pz, rr, pp, yy = m['pose']
    e = m['escala']
    lx, ly, lz = m['caja']
    uri = maq_rut.format(m['archivo'])
    return f"""
        <visual name="malla">
          <pose>{px} {py} {pz} {rr} {pp} {yy}</pose>
          <geometry><mesh><uri>{uri}</uri><scale>{e} {e} {e}</scale></mesh></geometry>
          <material><ambient>{r} {g} {b} 1</ambient><diffuse>{r} {g} {b} 1</diffuse></material>
        </visual>
        <collision name="caja_col">
          <pose>0 0 {lz / 2} 0 0 0</pose>
          <geometry><box><size>{lx} {ly} {lz}</size></box></geometry>
        </collision>"""


# ---------------------------------------------------------------- tornillos sueltos
# Tornillo M4x20 de GrabCAD (7 x 24 x 7 mm, acostado sobre el piso).
TORNILLO = {'archivo': 'tornillo.stl', 'escala': 0.002,   # x2 para que se alcance a ver en la camara
            'centro': (3.5, 12.0, 0.0), 'color': GRIS}
# Posiciones junto a cada maquina, en coordenadas de la bandera:
#   (a lo largo de la linea, hacia afuera, giro en radianes)
TORNILLOS_CERCA = [(0.28, 0.40, 0.6), (-0.27, 0.47, 2.1)]


def tornillo(nombre, bx, by, yaw_, a_lo_largo, afuera, giro):
    tx = bx + math.cos(yaw_) * a_lo_largo + math.sin(yaw_) * afuera
    ty = by + math.sin(yaw_) * a_lo_largo - math.cos(yaw_) * afuera
    e = TORNILLO['escala']
    cx, cy, cz = TORNILLO['centro']
    r, g, b = TORNILLO['color']
    uri = maq_rut.format(TORNILLO['archivo'])
    return f"""    <model name="{nombre}">
      <static>true</static>
      <pose>{tx:.4f} {ty:.4f} 0 0 0 {yaw_ + giro:.4f}</pose>
      <link name="link">
        <visual name="malla">
          <pose>{-cx * e:.4f} {-cy * e:.4f} {-cz * e:.4f} 0 0 0</pose>
          <geometry><mesh><uri>{uri}</uri><scale>{e} {e} {e}</scale></mesh></geometry>
          <material><ambient>{r} {g} {b} 1</ambient><diffuse>{r} {g} {b} 1</diffuse></material>
        </visual>
      </link>
    </model>
"""


def maquina(nombre, tipo, bx, by, yaw_):
    # A la derecha de la linea = afuera del circuito (la pista va en sentido antihorario)
    mx = bx + math.sin(yaw_) * DIST_MAQUINA
    my = by - math.cos(yaw_) * DIST_MAQUINA
    return f"""    <model name="{nombre}">
      <static>true</static>
      <pose>{mx:.4f} {my:.4f} 0 0 0 {yaw_:.4f}</pose>
      <link name="link">{partes_stl(tipo) if tipo in maq_stl else partes_maquina(tipo)}
      </link>
    </model>
"""


if __name__ == '__main__':
    modelos = ''
    for i, (cx, cy, yw, largo) in enumerate(tramos):
        modelos += caja(f'linea_{i:02d}', cx, cy, yw, largo, ANCHO_CINTA, COLOR_CINTA, GROSOR / 2)
    for i, (cx, cy, yw, tipo_maq) in enumerate(banderas):
        if Bandera_poste:
            modelos += poste(f'poste_{i + 1}', cx, cy, yw, i + 1)
        else:
            modelos += caja(f'bandera_{i + 1}', cx, cy, yw, TAM_BANDERA, TAM_BANDERA, COLOR_BANDERA, GROSOR * 1.5)
            modelos += marcador(f'aruco_{i + 1}', cx, cy, yw, TAM_ARUCO, i + 1, GROSOR * 2.5)        
        if tipo_maq:
            modelos += maquina(f'maquina_{i + 1}_{tipo_maq}', tipo_maq, cx, cy, yw)
            for j, (al, af, gi) in enumerate(TORNILLOS_CERCA):
              modelos += tornillo(f'tornillo_{i + 1}_{j + 1}', cx, cy, yw, al, af, gi)

    pr, pg, pb = COLOR_PISO
    sdf = f'''<?xml version="1.0"?>
<!-- Generado con generar_pista.py: circuito con curvas redondas, rincones, {len(banderas)} banderas y maquinas -->
<sdf version="1.9">
  <world name="pista_world">

    <physics name="1ms" type="ignored">
      <max_step_size>0.001</max_step_size>
      <real_time_factor>1.0</real_time_factor>
    </physics>

    <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/>
    <plugin filename="gz-sim-user-commands-system" name="gz::sim::systems::UserCommands"/>
    <plugin filename="gz-sim-scene-broadcaster-system" name="gz::sim::systems::SceneBroadcaster"/>
    <plugin filename="gz-sim-sensors-system" name="gz::sim::systems::Sensors">
      <render_engine>ogre2</render_engine>
    </plugin>
    <plugin filename="gz-sim-imu-system" name="gz::sim::systems::Imu"/>

    <light type="directional" name="sol">
      <cast_shadows>true</cast_shadows>
      <pose>0 0 10 0 0 0</pose>
      <diffuse>0.9 0.9 0.9 1</diffuse>
      <specular>0.2 0.2 0.2 1</specular>
      <direction>-0.4 0.2 -0.9</direction>
    </light>

    <model name="piso">
      <static>true</static>
      <link name="link">
        <collision name="collision">
          <geometry><plane><normal>0 0 1</normal><size>20 20</size></plane></geometry>
        </collision>
        <visual name="visual">
          <geometry><plane><normal>0 0 1</normal><size>20 20</size></plane></geometry>
          <material>
            <ambient>{pr} {pg} {pb} 1</ambient>
            <diffuse>{pr} {pg} {pb} 1</diffuse>
          </material>
        </visual>
      </link>
    </model>

{modelos}  </world>
</sdf>
'''
    salida = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pista.sdf')
    with open(salida, 'w') as f:
        f.write(sdf)
    print(f'Escrito {salida}: {len(tramos)} tramos, {len(banderas)} banderas')
    print(f'Final en x={x:.3f}, y={y:.3f}, yaw={math.degrees(yaw):.1f} deg (inicio {INICIO})')