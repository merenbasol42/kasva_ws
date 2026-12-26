"""
Robotun görsel modellerini Blender ile üretir ve meshes/ altına .glb olarak yazar.

    blender -b -P src/kasva_description/scripts/build_meshes.py

Ölçüler metredir: x ileri, y sol, z yukarı. Buradaki bir ölçüyü değiştirirseniz
urdf/kasva.urdf.xacro içindeki karşılığını da değiştirin; çarpışma kutuları,
sensör konumları ve asansör yolu oradadır.
"""

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

MESHES_DIR = Path(__file__).resolve().parent.parent / 'meshes'

# Gövde (z yerden ölçülür)
LENGTH, WIDTH = 0.74, 0.55
CHAMFER = 0.09                      # köşelerin pahı
BOTTOM, SHOULDER, TOP = 0.035, 0.24, 0.30
BEVEL = 0.04                        # omuzdan yukarısı bu kadar içe eğilir
WALL = 0.012
DECK = 0.010                        # gövdenin üst kapağının kalınlığı
CAVITY_FLOOR = 0.18                 # asansör boşluğunun tabanı

# Lidar yarığı: önü ve iki yanı tekerin yakınına kadar açık. Lidar 234 derece görür, scan_filter
# 230'unu kullanır; bu açının içine giren parça taramada engel olur
SLOT_BOTTOM, SLOT_TOP = 0.12, 0.15
SLOT_BACK = 0.15                    # x, yarık buradan öne doğru açık

# Tekerler
WHEEL_RADIUS, WHEEL_WIDTH = 0.08, 0.05
ARCH_RADIUS = 0.094
CASTER_RADIUS = 0.029

# Asansör: levha, üst kapaktaki açıklığa her kenarda PLATE_GAP payla oturur
PLATE_X, PLATE_Y, PLATE_Z = 0.52, 0.40, 0.010
PLATE_GAP = 0.006
PLATE_CORNER, PLATE_EDGE = 0.025, 0.004     # köşe ve üst kenar yuvarlatma yarıçapı
SCREW_X, SCREW_Y = 0.19, 0.165       # öndekiler lidarın görüşünün hemen dışında
SCREW_LENGTH, SCREW_RADIUS = 0.235, 0.008

SEAM_X = 0.18                       # yan panellerin birleşme yeri

# Ad: (renk [sRGB], metaliklik, pürüzlülük)
MATERIALS = {
    'body': ((0.20, 0.22, 0.23), 0.0, 0.5),
    'dark': ((0.03, 0.03, 0.035), 0.0, 0.8),
    'tire': ((0.05, 0.05, 0.05), 0.0, 0.9),
    'rim': ((0.78, 0.79, 0.80), 0.2, 0.4),
    'plate': ((0.62, 0.64, 0.66), 0.2, 0.45),
    'steel': ((0.42, 0.43, 0.45), 0.5, 0.35),
    'white': ((0.93, 0.94, 0.94), 0.0, 0.5),
    'red': ((0.85, 0.04, 0.09), 0.0, 0.5),
    'yellow': ((0.95, 0.72, 0.05), 0.0, 0.5),
    'blue': ((0.16, 0.50, 0.85), 0.0, 0.5),
}


# --- Yardımcılar -----------------------------------------------------------

def material(name):
    found = bpy.data.materials.get(name)
    if found:
        return found
    color, metallic, roughness = MATERIALS[name]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in color]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    shader.inputs['Base Color'].default_value = (*linear, 1.0)
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Roughness'].default_value = roughness
    mat.diffuse_color = (*linear, 1.0)
    return mat


def add_object(name, bm, mat):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(material(mat))
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def loft(name, layers, mat):
    """Aynı sayıda köşesi olan kesitleri [(z, [(x, y), ...]), ...] katı cisme çevirir."""
    bm = bmesh.new()
    rings = [[bm.verts.new((x, y, z)) for x, y in outline] for z, outline in layers]
    count = len(rings[0])
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    for low, high in zip(rings, rings[1:]):
        for i in range(count):
            j = (i + 1) % count
            bm.faces.new((low[i], low[j], high[j], high[i]))
    return add_object(name, bm, mat)


def box(name, low, high, mat):
    (x0, y0, z0), (x1, y1, z1) = low, high
    outline = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return loft(name, [(z0, outline), (z1, outline)], mat)


def lathe(name, profile, mat, origin=(0, 0, 0), axis=(0, 0, 1), segments=48, smooth=True):
    """[(yarıçap, yükseklik), ...] profilini axis etrafında döndürür, iki ucu kapatır."""
    bm = bmesh.new()
    turn = Vector((0, 0, 1)).rotation_difference(Vector(axis)).to_matrix()
    rings = []
    for radius, height in profile:
        rings.append([
            bm.verts.new(turn @ Vector((radius * math.cos(a), radius * math.sin(a), height))
                         + Vector(origin))
            for a in (2 * math.pi * i / segments for i in range(segments))])
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    for low, high in zip(rings, rings[1:]):
        for i in range(segments):
            j = (i + 1) % segments
            face = bm.faces.new((low[i], low[j], high[j], high[i]))
            face.smooth = smooth
    bm.normal_update()
    # Keskin kenarlar yuvarlak görünmesin
    for edge in bm.edges:
        edge.smooth = len(edge.link_faces) == 2 and edge.calc_face_angle(0) < math.radians(35)
    return add_object(name, bm, mat)


def flat(name, polygons, mat, origin, right, up):
    """Çıkartma: [(u, v), ...] çokgenlerini origin noktasındaki düzleme yerleştirir."""
    right, up, origin = Vector(right).normalized(), Vector(up).normalized(), Vector(origin)
    normal = right.cross(up)
    bm = bmesh.new()
    for polygon in polygons:
        face = bm.faces.new([bm.verts.new(origin + u * right + v * up) for u, v in polygon])
        face.normal_update()
        if face.normal.dot(normal) < 0:
            face.normal_flip()
    return add_object(name, bm, mat)


def subtract(target, *cutters):
    for cutter in cutters:
        modifier = target.modifiers.new('cut', 'BOOLEAN')
        modifier.operation = 'DIFFERENCE'
        modifier.solver = 'EXACT'
        modifier.object = cutter
        bpy.context.view_layer.update()
        evaluated = target.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = bpy.data.meshes.new_from_object(evaluated)
        target.modifiers.clear()
        target.data = mesh
        bpy.data.objects.remove(cutter)


def export(name, objects):
    """Parçaları tek nesnede birleştirip meshes/<name>.glb dosyasına yazar."""
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.join()
    objects[0].name = objects[0].data.name = name
    bpy.ops.export_scene.gltf(
        filepath=str(MESHES_DIR / f'{name}.glb'), export_format='GLB',
        use_selection=True, export_apply=True,
        export_yup=False)           # Gazebo ve RViz ekseni çevirmez, z yukarı kalsın
    objects[0].hide_set(True)


# --- Şekiller ---------------------------------------------------------------

def octagon(inset=0.0):
    """Gövdenin üstten görünüşü, her kenardan inset kadar içeride."""
    x, y = LENGTH / 2 - inset, WIDTH / 2 - inset
    c = CHAMFER - inset * (2 - math.sqrt(2))
    return [(x, -y + c), (x, y - c), (x - c, y), (-x + c, y),
            (-x, y - c), (-x, -y + c), (-x + c, -y), (x - c, -y)]


def rounded_rectangle(x, y, radius, steps=8):
    """Köşeleri yuvarlatılmış dikdörtgen; x ve y yarım kenarlardır."""
    return [(cx * (x - radius) + radius * math.cos(a), cy * (y - radius) + radius * math.sin(a))
            for quarter, (cx, cy) in enumerate([(1, 1), (-1, 1), (-1, -1), (1, -1)])
            for a in (math.pi / 2 * (quarter + i / steps) for i in range(steps + 1))]


def circle(radius, center=(0, 0), segments=48):
    return [(center[0] + radius * math.cos(2 * math.pi * i / segments),
             center[1] + radius * math.sin(2 * math.pi * i / segments))
            for i in range(segments)]


def stroke(points, width):
    """Kırık çizgiyi width kalınlığında dörtgenlere çevirir."""
    quads = []
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        length = math.hypot(x1 - x0, y1 - y0)
        nx, ny = (y0 - y1) / length * width / 2, (x1 - x0) / length * width / 2
        quads.append([(x0 - nx, y0 - ny), (x1 - nx, y1 - ny),
                      (x1 + nx, y1 + ny), (x0 + nx, y0 + ny)])
    return quads


def text(name, body, size, mat, origin, right, up):
    """Ortalanmış yazıyı düz yüzeye çevirir."""
    curve = bpy.data.curves.new(name, 'FONT')
    curve.body, curve.size = body, size
    curve.align_x = curve.align_y = 'CENTER'
    curve.space_character = 1.25
    curve.offset = size * 0.012     # küçük yazı uzaktan da okunsun
    curve.resolution_u = 3
    temp = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(temp)
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(
        temp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(temp)
    right, up = Vector(right).normalized(), Vector(up).normalized()
    frame = Matrix((right, up, right.cross(up))).transposed().to_4x4()
    mesh.transform(Matrix.Translation(origin) @ frame)
    mesh.materials.clear()
    mesh.materials.append(material(mat))
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def logo(name, width, mat, origin, right, up):
    """EMYAX OTONOM SİSTEMLER logosu; harfler 5 birim genişlikte bir alana çizilir."""
    s = width / 5.0
    w = 0.17

    def scaled(polygons):
        return [[((x - 2.5) * s, y * s) for x, y in polygon] for polygon in polygons]

    letters = []
    for y in (0.085, 0.5, 0.915):                                       # E: üç çizgi
        letters += stroke([(0.05, y), (0.8, y)], w)
    letters += stroke([(1.05, 0), (1.05, 0.95), (1.45, 0.3), (1.85, 0.95), (1.85, 0)], w)
    letters += stroke([(2.1, 1.0), (2.5, 0.5), (2.5, 0)], w)
    letters += stroke([(2.9, 1.0), (2.5, 0.5)], w)
    letters += stroke([(3.0, 0), (3.42, 0.95), (3.84, 0)], w)           # A: çizgisiz
    letters += stroke([(4.05, 1.0), (4.9, 0)], w)
    arc = [(3.0 + 1.85 * math.cos(a), 0.75 + 0.95 * math.sin(a))
           for a in (math.radians(d) for d in range(20, 166, 5))]
    accents = stroke([(4.05, 0), (4.9, 1.0)], w) + stroke(arc, 0.07)
    accents += stroke([(-0.1, -0.42), (0.3, -0.42)], 0.06)
    accents += stroke([(4.7, -0.42), (5.1, -0.42)], 0.06)

    up_unit = Vector(up).normalized()
    normal = Vector(right).normalized().cross(up_unit)
    return [
        flat(f'{name}_letters', scaled(letters), mat, origin, right, up),
        flat(f'{name}_accents', scaled(accents), 'blue',
             Vector(origin) + 0.0003 * normal, right, up),
        text(f'{name}_text', 'OTONOM SİSTEMLER', 0.36 * s, mat,
             Vector(origin) - 0.42 * s * up_unit, right, up),
    ]


def wrapped_tape(name, corners, z0, z1, slant=0.0):
    """Gövdeyi saran reflektif şerit; slant son ucun üst köşesini geri çeker."""
    offset = 0.001
    bm = bmesh.new()
    points = [Vector((x, y, 0)) for x, y in corners]
    for i, (a, b) in enumerate(zip(points, points[1:])):
        along = (b - a).normalized()
        out = Vector((along.y, -along.x, 0))
        if out.dot((a + b) / 2) < 0:
            out = -out
        shift = out * offset
        pull = along * slant if i == len(points) - 2 else Vector()
        quad = [a + shift + Vector((0, 0, z0)), b + shift + Vector((0, 0, z0)),
                b + shift - pull + Vector((0, 0, z1)), a + shift + Vector((0, 0, z1))]
        face = bm.faces.new([bm.verts.new(v) for v in quad])
        face.normal_update()
        if face.normal.dot(out) < 0:
            face.normal_flip()
    return add_object(name, bm, 'white')


# --- Parçalar ---------------------------------------------------------------

def build_chassis():
    x_front, y_side = LENGTH / 2, WIDTH / 2
    body = loft('body', [(BOTTOM, octagon()), (SHOULDER, octagon()),
                         (TOP, octagon(BEVEL))], 'body')

    # Asansörün indiği boşluk; öndeki acil stop yuvasının duvarı yerinde kalır
    inner = octagon(BEVEL + WALL)
    cavity = loft('cavity', [(CAVITY_FLOOR, inner), (TOP - DECK, inner)], 'dark')
    subtract(cavity, box('keep', (0.272, -0.078, 0), (0.5, 0.078, 0.5), 'dark'))
    # Üst kapakta yalnızca levhanın geçeceği açıklık var
    hole = rounded_rectangle(PLATE_X / 2 + PLATE_GAP, PLATE_Y / 2 + PLATE_GAP,
                             PLATE_CORNER + PLATE_GAP)
    opening = loft('opening', [(TOP - DECK - 0.02, hole), (TOP + 0.05, hole)], 'dark')
    # Yeni yüzeyler kesen parçanın malzemesini alır
    recess = box('recess', (0.285, -0.065, 0.235), (0.5, 0.065, 0.5), 'dark')
    slot = box('slot', (SLOT_BACK, -0.5, SLOT_BOTTOM), (0.5, 0.5, SLOT_TOP), 'dark')

    arches = []
    for side in (1, -1):
        outline = [(-ARCH_RADIUS, -0.05), (ARCH_RADIUS, -0.05)]
        outline += [(ARCH_RADIUS * math.cos(a), WHEEL_RADIUS + ARCH_RADIUS * math.sin(a))
                    for a in (math.pi * i / 24 for i in range(25))]
        bm = bmesh.new()
        near, far = sorted((side * 0.21, side * 0.4))
        rings = [[bm.verts.new((x, y, z)) for x, z in outline] for y in (near, far)]
        bm.faces.new(rings[0])
        bm.faces.new(rings[1][::-1])
        for i in range(len(outline)):
            j = (i + 1) % len(outline)
            bm.faces.new((rings[0][j], rings[0][i], rings[1][i], rings[1][j]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        arches.append(add_object('arch', bm, 'dark'))
    subtract(body, cavity, opening, recess, slot, *arches)
    parts = [body]

    # Acil stop butonu
    base = (0.285, 0, 0.268)
    parts.append(lathe('stop_ring', [(0.023, 0), (0.023, 0.012), (0.020, 0.015)],
                       'yellow', base, (1, 0, 0)))
    parts.append(lathe('stop_neck', [(0.011, 0.015), (0.011, 0.024)], 'dark', base, (1, 0, 0)))
    parts.append(lathe('stop_button', [
        (0.013, 0.022), (0.019, 0.026), (0.019, 0.034), (0.016, 0.038), (0.008, 0.040)],
        'red', base, (1, 0, 0)))

    # Kamera bağlantısı ve kablosu
    parts.append(box('camera_plate', (x_front - 0.001, -0.022, 0.176),
                     (x_front + 0.004, 0.022, 0.222), 'dark'))
    parts.append(box('camera_arm', (x_front, -0.008, 0.185), (x_front + 0.022, 0.008, 0.200),
                     'dark'))
    cable = bpy.data.curves.new('cable', 'CURVE')
    cable.dimensions, cable.bevel_depth = '3D', 0.0022
    cable.bevel_resolution, cable.resolution_u = 2, 8
    spline = cable.splines.new('BEZIER')
    route = [(0.30, -0.045, 0.238), (0.355, -0.05, 0.243), (0.378, -0.057, 0.215),
             (0.383, -0.046, 0.195)]
    spline.bezier_points.add(len(route) - 1)
    for point, position in zip(spline.bezier_points, route):
        point.co = position
        point.handle_left_type = point.handle_right_type = 'AUTO'
    temp = bpy.data.objects.new('cable', cable)
    bpy.context.collection.objects.link(temp)
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(
        temp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(temp)
    mesh.materials.clear()
    mesh.materials.append(material('dark'))
    cable_mesh = bpy.data.objects.new('cable', mesh)
    bpy.context.collection.objects.link(cable_mesh)
    parts.append(cable_mesh)

    # Reflektif şeritler: önde ve arkada, ortada bir, köşeleri saran iki
    tape_low, tape_high = 0.154, 0.170
    for end in (1, -1):
        x = end * x_front
        parts.append(wrapped_tape('tape_mid', [(x, -0.05), (x, 0.05)], tape_low, tape_high))
        for side in (1, -1):
            parts.append(wrapped_tape('tape_corner', [
                (x, side * 0.095), (x, side * (y_side - CHAMFER)),
                (end * (x_front - CHAMFER), side * y_side), (end * 0.235, side * y_side)],
                tape_low, tape_high, slant=0.014))

    # Ön yüz: robotun solunda bayrak, sağında logo
    parts.append(flat('flag', [circle(0.031)], 'red',
                      (x_front + 0.001, 0.13, 0.206), (0, 1, 0), (0, 0, 1)))
    outer, inner_c = 0.0135, (-0.0045, 0)
    crescent = []
    # Hilal: dış daireden, sağa kaymış iç daire çıkarılır
    r_in, shift = 0.0108, 0.0034
    cut = (outer ** 2 - r_in ** 2 + shift ** 2) / (2 * shift)
    a_out = math.acos(cut / outer)
    a_in = math.atan2(outer * math.sin(a_out), cut - shift)
    steps = 40
    for i in range(steps):
        quad = []
        for t, radius, start, cx in ((i, outer, a_out, 0), (i + 1, outer, a_out, 0),
                                     (i + 1, r_in, a_in, shift), (i, r_in, a_in, shift)):
            a = start + (2 * math.pi - 2 * start) * t / steps
            quad.append((inner_c[0] + cx + radius * math.cos(a), radius * math.sin(a)))
        # Uçlarda iki yay birleşir, tekrarlanan köşeyi at
        crescent.append([p for k, p in enumerate(quad)
                         if math.dist(p, quad[k - 1]) > 1e-7])
    star = []
    for i in range(10):
        radius = 0.0068 if i % 2 == 0 else 0.0068 * 0.382
        a = math.pi + math.pi * i / 5   # bir ucu hilale bakar
        star.append((0.0125 + radius * math.cos(a), radius * math.sin(a)))
    parts.append(flat('flag_symbols', crescent + [star], 'white',
                      (x_front + 0.0014, 0.13, 0.206), (0, 1, 0), (0, 0, 1)))
    parts.append(flat('badge', [circle(0.031)], 'white',
                      (x_front + 0.001, -0.13, 0.206), (0, 1, 0), (0, 0, 1)))
    parts += logo('badge_logo', 0.046, 'body', (x_front + 0.0014, -0.13, 0.203),
                  (0, 1, 0), (0, 0, 1))

    # Yan yüzler: logo, panel çizgileri, cıvatalar
    slope = Vector((0, -BEVEL, TOP - SHOULDER))
    for side in (1, -1):
        y = side * (y_side + 0.001)
        right = (-side, 0, 0)
        parts += logo('side_logo', 0.115, 'white', (0, y, 0.200), right, (0, 0, 1))
        for x in (SEAM_X, -SEAM_X):
            # Lidar yarığının önünden geçen çizgi ışınları keserdi
            spans = ([(BOTTOM, SLOT_BOTTOM), (SLOT_TOP, SHOULDER)] if x > SLOT_BACK
                     else [(BOTTOM, SHOULDER)])
            line = [[(-0.001, low - BOTTOM), (0.001, low - BOTTOM), (0.001, high - BOTTOM),
                     (-0.001, high - BOTTOM)] for low, high in spans]
            parts.append(flat('seam', line, 'dark', (x, side * (y_side + 0.0006), BOTTOM),
                              right, (0, 0, 1)))
            up = Vector((0, side * slope.y, slope.z))
            line = [[(-0.001, 0), (0.001, 0), (0.001, up.length), (-0.001, up.length)]]
            normal = Vector(right).cross(up).normalized()
            parts.append(flat('seam', line, 'dark',
                              Vector((x, side * y_side, SHOULDER)) + 0.0006 * normal, right, up))
            for dx in (-0.016, 0.016):
                for z in (0.055, 0.222):
                    parts.append(lathe('bolt', [(0.0055, 0), (0.0055, 0.002), (0.004, 0.0032)],
                                       'rim', (x + dx, side * y_side, z), (0, side, 0), 16))
    export('chassis', parts)


def build_wheel():
    """Teker z ekseninde döner, +z dış yüzüdür."""
    h = WHEEL_WIDTH / 2
    r = WHEEL_RADIUS
    parts = [lathe('tire', [(r - 0.022, -h), (r - 0.004, -h), (r, -h + 0.005), (r, h - 0.005),
                            (r - 0.004, h), (r - 0.022, h)], 'tire', segments=64)]
    parts.append(lathe('disc', [(0.058, h - 0.002), (0.058, h + 0.001), (0.055, h + 0.003),
                                (0.022, h + 0.003), (0.019, h + 0.006), (0.010, h + 0.006)],
                       'rim', segments=64))
    for i in range(6):
        a = math.pi / 6 + i * math.pi / 3
        parts.append(lathe('nut', [(0.0055, 0), (0.0055, 0.006)], 'dark',
                           (0.038 * math.cos(a), 0.038 * math.sin(a), h + 0.002),
                           segments=6, smooth=False))
    export('wheel', parts)


def build_caster():
    r = CASTER_RADIUS
    export('caster', [
        lathe('roller', [(r - 0.003, -0.011), (r, -0.008), (r, 0.008), (r - 0.003, 0.011)],
              'red', axis=(0, 1, 0), segments=32),
        lathe('axle', [(0.007, -0.015), (0.007, 0.015)], 'steel', axis=(0, 1, 0), segments=16),
    ])


def build_lift():
    """Plaka ve dört vidalı mil. Orijin, plakanın alt yüzünün ortasıdır."""
    layers = [(0, 0)] + [
        (PLATE_Z - PLATE_EDGE * (1 - math.sin(a)), PLATE_EDGE * (1 - math.cos(a)))
        for a in (math.pi / 2 * i / 5 for i in range(6))]
    plate = loft('plate', [
        (z, rounded_rectangle(PLATE_X / 2 - inset, PLATE_Y / 2 - inset, PLATE_CORNER - inset))
        for z, inset in layers], 'plate')
    # Yuvarlatılan kenar pürüzsüz, geniş alt ve üst yüz düz görünsün
    for face in plate.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    caps = {key for face in plate.data.polygons if not face.use_smooth
            for key in face.edge_keys}
    for edge in plate.data.edges:
        edge.use_edge_sharp = edge.key in caps
    parts = [plate]
    pitch, segments, per_turn = 0.007, 12, 4
    rows = round(SCREW_LENGTH / pitch) * per_turn
    for sx in (1, -1):
        for sy in (1, -1):
            x, y = sx * SCREW_X, sy * SCREW_Y
            parts.append(box('block', (x - 0.022, y - 0.022, -0.014),
                             (x + 0.022, y + 0.022, 0), 'plate'))
            bm = bmesh.new()
            rings = []
            for row in range(rows + 1):
                z = -SCREW_LENGTH * row / rows
                ring = []
                for i in range(segments):
                    phase = (z / pitch - i / segments) % 1.0
                    radius = SCREW_RADIUS - 0.0025 * abs(2 * phase - 1)
                    a = 2 * math.pi * i / segments
                    ring.append(bm.verts.new(
                        (x + radius * math.cos(a), y + radius * math.sin(a), z)))
                rings.append(ring)
            for high, low in zip(rings, rings[1:]):
                for i in range(segments):
                    j = (i + 1) % segments
                    bm.faces.new((low[i], low[j], high[j], high[i]))
            bm.faces.new(rings[-1][::-1])
            parts.append(add_object('screw', bm, 'steel'))
    export('lift', parts)


def build_camera():
    """Orijin merceklerin ortasıdır, x ileri bakar."""
    outline = [(0.045 - 0.0125 + 0.0125 * math.cos(a), 0.0125 * math.sin(a))
               for a in (math.pi * (i / 12 - 0.5) for i in range(13))]
    outline += [(-u, -v) for u, v in outline]
    bm = bmesh.new()
    rings = [[bm.verts.new((x, y, z)) for y, z in outline] for x in (-0.025, -0.001)]
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[1])
    for i in range(len(outline)):
        j = (i + 1) % len(outline)
        bm.faces.new((rings[0][i], rings[0][j], rings[1][j], rings[1][i]))
    parts = [add_object('case', bm, 'rim')]
    window = [(u * 0.9, v * 0.72) for u, v in outline]
    parts.append(flat('window', [window], 'dark', (-0.0006, 0, 0), (0, 1, 0), (0, 0, 1)))
    for y in (-0.030, -0.010, 0.022):
        parts.append(flat('lens', [circle(0.0045, segments=20)], 'steel',
                          (-0.0003, y, 0), (0, 1, 0), (0, 0, 1)))
    export('camera', parts)


def build_lidar():
    """Orijin tarama düzlemindedir."""
    export('lidar', [
        lathe('base', [(0.033, -0.0145), (0.033, -0.007)], 'steel'),
        lathe('head', [(0.030, -0.007), (0.030, 0.011), (0.027, 0.013)], 'dark'),
    ])


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    MESHES_DIR.mkdir(exist_ok=True)
    for build in (build_chassis, build_wheel, build_caster, build_lift,
                  build_camera, build_lidar):
        build()


main()
