"""A cracked glass blender jug on a kitchen counter, rendered with Cycles.

Run: blender -b -P cracked-jug-scene.py -- OUT.png WIDTH HEIGHT SAMPLES
"""

import math
import random
import sys

import bmesh
import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1 :]
OUT, W, H, SAMPLES = argv[0], int(argv[1]), int(argv[2]), int(argv[3])
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def mat(name, **kw):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    for k, v in kw.items():
        b.inputs[k].default_value = v
    return m, b, m.node_tree


def add(obj, m):
    obj.data.materials.append(m)
    return obj


# ---------- counter: pale stone with fine speckle ----------
stone, sb, nt = mat("stone", **{"Roughness": 0.32})
noise = nt.nodes.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 180
noise.inputs["Detail"].default_value = 8
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.42
ramp.color_ramp.elements[0].color = (0.50, 0.47, 0.43, 1)
ramp.color_ramp.elements[1].position = 0.62
ramp.color_ramp.elements[1].color = (0.80, 0.78, 0.74, 1)
big = nt.nodes.new("ShaderNodeTexNoise")
big.inputs["Scale"].default_value = 3
mix = nt.nodes.new("ShaderNodeMixRGB")
mix.blend_type = "MULTIPLY"
mix.inputs["Fac"].default_value = 0.25
nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
nt.links.new(ramp.outputs["Color"], mix.inputs[1])
nt.links.new(big.outputs["Color"], mix.inputs[2])
nt.links.new(mix.outputs["Color"], sb.inputs["Base Color"])
bump = nt.nodes.new("ShaderNodeBump")
bump.inputs["Strength"].default_value = 0.05
nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
nt.links.new(bump.outputs["Normal"], sb.inputs["Normal"])
bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 4, 0))
add(bpy.context.object, stone)

# ---------- back wall: off-white tiles, far out of focus ----------
wall, wb, wt = mat("wall", **{"Roughness": 0.25})
brick = wt.nodes.new("ShaderNodeTexBrick")
brick.inputs["Color1"].default_value = (0.20, 0.27, 0.25, 1)
brick.inputs["Color2"].default_value = (0.18, 0.25, 0.23, 1)
brick.inputs["Mortar"].default_value = (0.55, 0.55, 0.52, 1)
brick.inputs["Scale"].default_value = 7.0
brick.inputs["Mortar Size"].default_value = 0.006
brick.offset = 0.0
wt.links.new(brick.outputs["Color"], wb.inputs["Base Color"])
bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 5.5, 0), rotation=(math.radians(90), 0, 0))
add(bpy.context.object, wall)

# ---------- blender base: rounded dark plastic box ----------
plastic, pb, _ = mat(
    "plastic",
    **{"Base Color": (0.018, 0.018, 0.02, 1), "Roughness": 0.45, "Specular IOR Level": 0.3},
)
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.42))
base = bpy.context.object
base.scale = (1.55, 1.45, 0.84)
bev = base.modifiers.new("b", "BEVEL")
bev.width = 0.12
bev.segments = 6
add(base, plastic)
bpy.ops.object.shade_smooth()
chrome, cb, _ = mat(
    "chrome", **{"Base Color": (0.8, 0.8, 0.82, 1), "Metallic": 1.0, "Roughness": 0.18}
)
bpy.ops.mesh.primitive_cylinder_add(
    radius=0.2, depth=0.12, location=(0, -0.76, 0.45), rotation=(math.radians(90), 0, 0)
)
add(bpy.context.object, chrome)
bpy.ops.object.shade_smooth()
led, lb, _ = mat(
    "led",
    **{"Base Color": (0.1, 0.4, 1, 1), "Emission Color": (0.1, 0.45, 1, 1), "Emission Strength": 3},
)
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.025, location=(0.42, -0.73, 0.55))
add(bpy.context.object, led)
# collar the jug sits in
bpy.ops.mesh.primitive_cylinder_add(radius=0.68, depth=0.16, location=(0, 0, 0.92), vertices=64)
add(bpy.context.object, plastic)
bpy.ops.object.shade_smooth()


# ---------- jug: lathe profile, solidified glass ----------
def r_at(z):  # outer radius of the jug at height z (above the collar)
    t = (z - 1.0) / 1.9
    return 0.56 + 0.22 * t + 0.03 * math.sin(t * math.pi)


bm = bmesh.new()
rings, segs = 40, 96
verts = []
for i in range(rings + 1):
    z = 1.0 + 1.9 * i / rings
    ring = []
    for j in range(segs):
        a = 2 * math.pi * j / segs
        r = r_at(z)
        if z > 2.78:  # a pouring lip toward +x
            r += 0.10 * max(0, math.cos(a)) ** 8 * (z - 2.78) / 0.12
        ring.append(bm.verts.new((r * math.cos(a), r * math.sin(a), z)))
    verts.append(ring)
for i in range(rings):
    for j in range(segs):
        bm.faces.new(
            (verts[i][j], verts[i][(j + 1) % segs], verts[i + 1][(j + 1) % segs], verts[i + 1][j])
        )
bottom = bm.faces.new(verts[0][::-1])
me = bpy.data.meshes.new("jug")
bm.to_mesh(me)
jug = bpy.data.objects.new("jug", me)
scene.collection.objects.link(jug)
sol = jug.modifiers.new("s", "SOLIDIFY")
sol.thickness = 0.035
sol.offset = -1
jug.modifiers.new("sub", "SUBSURF").levels = 1
glass, gb, _ = mat(
    "glass",
    **{
        "Base Color": (0.93, 0.97, 0.98, 1),
        "Roughness": 0.02,
        "IOR": 1.5,
        "Transmission Weight": 1.0,
    },
)
add(jug, glass)
for p in me.polygons:
    p.use_smooth = True

# measuring marks on the side facing the camera
mark, mb, _ = mat("mark", **{"Base Color": (0.85, 0.85, 0.85, 1), "Roughness": 0.4})
for k, z in enumerate([1.35, 1.65, 1.95, 2.25, 2.55]):
    a0 = math.radians(-128)
    r = r_at(z) + 0.004
    length = 0.16 if k % 2 == 0 else 0.09
    curve = bpy.data.curves.new("m", "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = 0.006
    sp = curve.splines.new("POLY")
    sp.points.add(1)
    for n, da in enumerate((0, length / r)):
        sp.points[n].co = (r * math.cos(a0 + da), r * math.sin(a0 + da), z, 1)
    o = bpy.data.objects.new("mark", curve)
    scene.collection.objects.link(o)
    o.data.materials.append(mark)

# lid and handle
bpy.ops.mesh.primitive_cylinder_add(radius=0.81, depth=0.12, location=(0, 0, 2.96), vertices=96)
add(bpy.context.object, plastic)
bpy.ops.object.shade_smooth()
bpy.ops.mesh.primitive_cylinder_add(radius=0.22, depth=0.14, location=(0, 0, 3.08), vertices=48)
add(bpy.context.object, plastic)
bpy.ops.object.shade_smooth()
hc = bpy.data.curves.new("handle", "CURVE")
hc.dimensions = "3D"
hc.bevel_depth = 0.07
hc.bevel_resolution = 4
hc.use_fill_caps = True
sp = hc.splines.new("BEZIER")
sp.bezier_points.add(2)
for n, (co) in enumerate([(-0.74, 0.0, 2.62), (-1.15, 0.0, 2.05), (-0.62, 0.0, 1.38)]):
    bp = sp.bezier_points[n]
    bp.co = co
    bp.handle_left_type = bp.handle_right_type = "AUTO"
handle = bpy.data.objects.new("handle", hc)
scene.collection.objects.link(handle)
handle.data.materials.append(plastic)


# ---------- the crack: bright fracture lines on the glass, facing the camera ----------
crack, kb, kt = mat(
    "crack",
    **{
        "Base Color": (1, 1, 1, 1),
        "Roughness": 0.15,
        "Metallic": 0.3,
        "Emission Color": (1, 1, 1, 1),
        "Emission Strength": 0.9,
    },
)
edge, eb, _ = mat("edge", **{"Base Color": (0.02, 0.02, 0.02, 1), "Roughness": 0.3})


def crack_line(z0, a0, steps, dz, spread, width):
    pts, z, a = [], z0, a0
    for _ in range(steps):
        r = r_at(z) + 0.002
        pts.append((r * math.cos(a), r * math.sin(a), z))
        z += dz * (0.6 + random.random() * 0.8)
        a += random.uniform(-spread, spread)
    c = bpy.data.curves.new("crack", "CURVE")
    c.dimensions = "3D"
    c.bevel_depth = width
    s = c.splines.new("POLY")
    s.points.add(len(pts) - 1)
    for n, p in enumerate(pts):
        s.points[n].co = (*p, 1)
    o = bpy.data.objects.new("crack", c)
    scene.collection.objects.link(o)
    o.data.materials.append(crack)
    # the dark refracted edge beside each bright fracture line
    c2 = c.copy()
    c2.bevel_depth = width * 0.7
    o2 = bpy.data.objects.new("edge", c2)
    scene.collection.objects.link(o2)
    o2.data.materials.clear()
    o2.data.materials.append(edge)
    o2.rotation_euler[2] = 0.006
    return pts


front = math.radians(-78)
main = crack_line(1.12, front, 30, 0.052, 0.06, 0.0055)
for k in (5, 11, 17):
    a = math.atan2(main[k][1], main[k][0])
    crack_line(main[k][2], a, 9, random.choice((-1, 1)) * 0.028, 0.11, 0.0035)
# a small chip at the start of the crack, and a shard on the counter
bpy.ops.mesh.primitive_ico_sphere_add(radius=0.05, subdivisions=1, location=(0.9, -1.2, 0.012))
shard = bpy.context.object
shard.scale = (1.4, 0.8, 0.18)
shard.rotation_euler = (0, 0, 0.6)
add(shard, glass)

# ---------- light, world, camera ----------
world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
sky = world.node_tree.nodes.new("ShaderNodeTexSky")
sky.sky_type = "NISHITA"
sky.sun_elevation = math.radians(25)
sky.sun_rotation = math.radians(200)
bg = world.node_tree.nodes["Background"]
bg.inputs["Strength"].default_value = 0.12
world.node_tree.links.new(sky.outputs["Color"], bg.inputs["Color"])

bpy.ops.object.light_add(type="AREA", location=(-4.5, -2.5, 4.2))
key = bpy.context.object
key.data.energy = 1500
key.data.size = 3.5
key.data.color = (1.0, 0.96, 0.9)
key.rotation_euler = (Vector((0, 0, 1.6)) - key.location).to_track_quat("-Z", "Y").to_euler()
bpy.ops.object.light_add(type="AREA", location=(4.5, -3.5, 2.5))
fill = bpy.context.object
fill.data.energy = 350
fill.data.size = 5
fill.rotation_euler = (Vector((0, 0, 1.6)) - fill.location).to_track_quat("-Z", "Y").to_euler()
bpy.ops.object.light_add(type="AREA", location=(1.5, 3.5, 4.0))
rim = bpy.context.object
rim.data.energy = 500
rim.data.size = 2
rim.rotation_euler = (Vector((0, 0, 1.8)) - rim.location).to_track_quat("-Z", "Y").to_euler()

bpy.ops.object.camera_add(location=(1.0, -7.9, 2.9))
cam = bpy.context.object
scene.camera = cam
target = Vector((0.05, 0, 1.6))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.lens = 52
cam.data.dof.use_dof = True
cam.data.dof.aperture_fstop = 0.8
cam.data.dof.focus_distance = (target - cam.location).length - 0.6

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 10
scene.cycles.transmission_bounces = 10
scene.cycles.glossy_bounces = 6
scene.cycles.caustics_reflective = False
scene.cycles.caustics_refractive = False
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = -0.7
scene.render.resolution_x, scene.render.resolution_y = W, H
scene.render.filepath = OUT
scene.render.image_settings.file_format = "PNG"
bpy.ops.render.render(write_still=True)
