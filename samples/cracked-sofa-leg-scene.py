"""The corner of a fabric sofa with a split oak leg, on a wooden floor, rendered with Cycles.
Built at real size (metres), so the depth of field behaves like a phone camera's.

Run: blender -b -P cracked-sofa-leg-scene.py -- OUT.png WIDTH HEIGHT SAMPLES
"""

import math
import random
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1 :]
OUT, W, H, SAMPLES = argv[0], int(argv[1]), int(argv[2]), int(argv[3])
random.seed(3)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def mat(name, **kw):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    for k, v in kw.items():
        b.inputs[k].default_value = v
    return m, b, m.node_tree


def wood(name, light, dark, scale, stretch):
    m, b, nt = mat(name, **{"Roughness": 0.45})
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = stretch
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.inputs["Scale"].default_value = scale
    wave.inputs["Distortion"].default_value = 6
    wave.inputs["Detail"].default_value = 6
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*dark, 1)
    ramp.color_ramp.elements[1].color = (*light, 1)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], wave.inputs["Vector"])
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


# floor: pale oak planks
floor_m = wood("floor", (0.62, 0.46, 0.30), (0.42, 0.29, 0.17), 3, (1, 12, 1))
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 1, 0))
bpy.context.object.data.materials.append(floor_m)
# plank seams
seam, _, _ = mat("seam", **{"Base Color": (0.12, 0.08, 0.05, 1), "Roughness": 0.8})
for k in range(-10, 12):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(k * 0.14, 1, 0.0002))
    o = bpy.context.object
    o.scale = (0.0015, 6, 0.0004)
    o.data.materials.append(seam)

# wall far behind
wall, _, _ = mat("wall", **{"Base Color": (0.78, 0.76, 0.72, 1), "Roughness": 0.8})
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 2.4, 1.5), rotation=(math.radians(90), 0, 0))
bpy.context.object.data.materials.append(wall)

# sofa body: bevelled block in woven blue-grey fabric
fab, fb, ft = mat("fabric", **{"Roughness": 0.9})
fn = ft.nodes.new("ShaderNodeTexNoise")
fn.inputs["Scale"].default_value = 900
fn.inputs["Detail"].default_value = 4
fr = ft.nodes.new("ShaderNodeValToRGB")
fr.color_ramp.elements[0].color = (0.10, 0.13, 0.17, 1)
fr.color_ramp.elements[1].color = (0.20, 0.25, 0.31, 1)
ft.links.new(fn.outputs["Fac"], fr.inputs["Fac"])
ft.links.new(fr.outputs["Color"], fb.inputs["Base Color"])
fbump = ft.nodes.new("ShaderNodeBump")
fbump.inputs["Strength"].default_value = 0.3
ft.links.new(fn.outputs["Fac"], fbump.inputs["Height"])
ft.links.new(fbump.outputs["Normal"], fb.inputs["Normal"])
bpy.ops.mesh.primitive_cube_add(size=1, location=(-0.9, 0.45, 0.36))
sofa = bpy.context.object
sofa.scale = (2.0, 0.9, 0.42)
bv = sofa.modifiers.new("b", "BEVEL")
bv.width = 0.035
bv.segments = 8
sofa.data.materials.append(fab)
bpy.ops.object.shade_smooth()
# a cushion line along the seat front
bpy.ops.mesh.primitive_cube_add(size=1, location=(-0.9, 0.02, 0.62))
cush = bpy.context.object
cush.scale = (2.0, 0.06, 0.2)
bv = cush.modifiers.new("b", "BEVEL")
bv.width = 0.03
bv.segments = 8
cush.data.materials.append(fab)
bpy.ops.object.shade_smooth()

# legs: tapered oak cylinders; the front-right one is split
leg_m = wood("leg", (0.70, 0.50, 0.30), (0.46, 0.31, 0.17), 18, (1, 1, 0.25))
for x, y in ((0.06, 0.06), (0.06, 0.84), (-1.86, 0.06)):
    bpy.ops.mesh.primitive_cone_add(
        radius1=0.017, radius2=0.024, depth=0.15, vertices=48, location=(x, y, 0.075)
    )
    o = bpy.context.object
    o.data.materials.append(leg_m)
    bpy.ops.object.shade_smooth()

leg_x, leg_y = 0.06, 0.06


def leg_r(z):
    return 0.017 + 0.007 * z / 0.15


crack_m, _, _ = mat("crack", **{"Base Color": (0.03, 0.02, 0.01, 1), "Roughness": 0.9})
pale_m, _, _ = mat("pale", **{"Base Color": (0.85, 0.68, 0.45, 1), "Roughness": 0.7})


def crack(z0, z1, a0, twist, width, m, out=0.0004, steps=26):
    c = bpy.data.curves.new("c", "CURVE")
    c.dimensions = "3D"
    c.bevel_depth = width
    s = c.splines.new("POLY")
    s.points.add(steps - 1)
    for n in range(steps):
        t = n / (steps - 1)
        z = z0 + (z1 - z0) * t
        a = a0 + twist * t + random.uniform(-0.05, 0.05)
        r = leg_r(z) + out
        s.points[n].co = (leg_x + r * math.cos(a), leg_y + r * math.sin(a), z, 1)
        s.points[n].radius = math.sin(math.pi * min(1, t * 1.15)) ** 0.6 + 0.05
    o = bpy.data.objects.new("crack", c)
    scene.collection.objects.link(o)
    o.data.materials.append(m)


front = math.radians(-100)
crack(0.012, 0.142, front, 0.5, 0.0011, crack_m)  # the main split
crack(0.014, 0.140, front + 0.035, 0.5, 0.0005, pale_m, out=0.0007)  # raw wood along its edge
crack(0.07, 0.118, front + 0.15, 0.25, 0.0005, crack_m)  # a shorter one beside it
# a splinter lifting out of the split
bpy.ops.mesh.primitive_cube_add(
    size=1,
    location=(leg_x + 0.022 * math.cos(front + 0.2), leg_y + 0.022 * math.sin(front + 0.2), 0.05),
)
sp = bpy.context.object
sp.scale = (0.0018, 0.0012, 0.03)
sp.rotation_euler = (0.28, 0.05, front)
sp.data.materials.append(pale_m)
# a few wood chips on the floor
for _ in range(4):
    bpy.ops.mesh.primitive_cube_add(
        size=1,
        location=(0.05 + random.uniform(0.01, 0.06), -0.05 - random.uniform(0, 0.05), 0.0006),
    )
    o = bpy.context.object
    o.scale = (random.uniform(0.002, 0.005), random.uniform(0.0015, 0.003), 0.0008)
    o.rotation_euler[2] = random.uniform(0, 3)
    o.data.materials.append(pale_m)

# light from a window on the left, soft fill, world
world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.55, 0.6, 0.7, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.25
for loc, energy, size in (((-1.2, -1.0, 1.0), 220, 1.2), ((1.0, -1.2, 0.6), 50, 1.5)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    light = bpy.context.object
    light.data.energy = energy
    light.data.size = size
    light.rotation_euler = (
        (Vector((leg_x, leg_y, 0.08)) - light.location).to_track_quat("-Z", "Y").to_euler()
    )

bpy.ops.object.camera_add(location=(0.18, -0.33, 0.2))
cam = bpy.context.object
scene.camera = cam
target = Vector((leg_x - 0.02, leg_y, 0.09))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.lens = 35
cam.data.dof.use_dof = True
cam.data.dof.aperture_fstop = 2.0
cam.data.dof.focus_distance = (Vector((leg_x, leg_y - 0.02, 0.08)) - cam.location).length

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = False
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = -1.0
scene.render.resolution_x, scene.render.resolution_y = W, H
scene.render.filepath = OUT
scene.render.image_settings.file_format = "PNG"
bpy.ops.render.render(write_still=True)
