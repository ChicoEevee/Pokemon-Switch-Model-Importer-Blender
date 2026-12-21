# Copyright (c) 2019 Reisyukaku
#
# This program is free software; you can redistribute it and/or modify it
# under the terms and conditions of the GNU General Public License,
# version 2, as published by the Free Software Foundation.
#
# This program is distributed in the hope it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
# FITNESS FOR A PARTICULAR PURPOSE.  See the GNU General Public License for
# more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

import bpy
import mathutils
from mathutils import Matrix
from math import radians

import os.path
import sys
import struct
import requests
from enum import IntEnum

from .GFLib.Model.Model import Model

blender_version = bpy.app.version
class BufferFormat(IntEnum):
    Float = 0
    HalfFloat = 1
    Byte = 3
    Short = 5
    BytesAsFloat = 8
    
class WrapMode(IntEnum):
    Repeat = 0
    Clamp = 1
    Mirror = 2
    
class BoneType(IntEnum):
    NoSkinning = 0
    HasSkinning = 1

# #####################################################
# Utils
# #####################################################
def CalcStride(type, cnt):
    ret = 0
    if type == BufferFormat.Float:
        ret = 4 * cnt
    if type == BufferFormat.HalfFloat:
        ret = 2 * cnt
    if type == BufferFormat.Byte:
        ret = cnt
    if type == BufferFormat.Short:
        ret = 2 * cnt
    if type == BufferFormat.BytesAsFloat:
        ret = 1 * cnt
    return ret
    
def GetMatValue(mat, param):
    for v in range(mat.ValuesLength()):
        if mat.Values(v).Name().decode('utf-8') == param:
            return mat.Values(v).Value()
    return None
    
def RotateObj(obj, angle, axis):
    rot_mat = Matrix.Rotation(radians(angle), 4, axis)

    orig_loc, orig_rot, orig_scale = obj.matrix_world.decompose()
    orig_loc_mat = Matrix.Translation(orig_loc)
    orig_rot_mat = orig_rot.to_matrix().to_4x4()
    orig_scale_mat = Matrix.Scale(orig_scale[0],4,(1,0,0)) @ Matrix.Scale(orig_scale[1],4,(0,1,0)) @ Matrix.Scale(orig_scale[2],4,(0,0,1))

    obj.matrix_world = orig_loc_mat @ rot_mat @ orig_rot_mat @ orig_scale_mat 
    
# #####################################################
# Model
# #####################################################
def BuildArmature(mon, filename):
    armature = bpy.data.armatures.new(filename)
    armature_obj = bpy.data.objects.new(armature.name, armature)            
    bpy.context.collection.objects.link(armature_obj)
    armature_obj.select_set(True)
    bpy.context.view_layer.objects.active = armature_obj
    bone_id_map = []
    boneLen = mon.BonesLength()
    print("Total bones: %d" % boneLen)
    bpy.ops.object.mode_set(mode='EDIT')
    global_matrix = (Matrix.Scale(1, 4))
    for i in range(boneLen):
        bone = mon.Bones(i)
        bname = bone.Name().decode("utf-8")
        if bone.RigidCheck():
            print(bone.RigidCheck().Unknown1())
        else:
            bone_id_map.append(bname)
        btype = bone.BoneType()
        transVec = bone.Translation()
        rotVec = bone.Rotation()
        scaleVec = bone.Scale()
        parent = bone.Parent()
        vis = bone.Visible()
        bone_matrix = mathutils.Matrix.LocRotScale(
            (transVec.X(), transVec.Y(), transVec.Z()),
            mathutils.Euler((rotVec.X(), rotVec.Y(), rotVec.Z())),
            (scaleVec.X(), scaleVec.Y(), scaleVec.Z()))
        eb = armature.edit_bones.new(bname)
        eb.head = (0,0,0)
        eb.tail = (0,0,10.)
        eb.matrix = bone_matrix
        eb.use_inherit_rotation = True
        if blender_version[0] >= 4:
            eb.inherit_scale = 'NONE'
        else:
            eb.use_inherit_scale = False
        if btype == BoneType.HasSkinning:
            eb.use_deform = True
        if parent >= 0:
            eb.parent = bpy.data.armatures[armature.name].edit_bones[parent]
            eb.matrix = eb.parent.matrix @ bone_matrix
        
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    return bone_id_map, armature_obj

lta_rows = 16
texture_cache = {}

def GetMatSwitch(mat, param):
    for v in range(mat.SwitchesLength()):
        if mat.Switches(v).Name().decode('utf-8') == param:
            return mat.Switches(v).Value()
    return False

def GetMatColor(mat, param):
    for v in range(mat.ColorsLength()):
        if mat.Colors(v).Name().decode('utf-8') == param:
            color = mat.Colors(v).Color()
            return (color.R(), color.G(), color.B(), 1.0)
    return None

def FindTexture(filep, texname):
    texture_path = os.path.join(filep, texname + ".png")
    if os.path.exists(texture_path):
        return texture_path
    search_path = os.path.dirname(os.path.dirname(os.path.dirname(os.path.normpath(filep))))
    if search_path not in texture_cache:
        texture_cache[search_path] = {}
        for root, dirs, files in os.walk(search_path):
            for f in files:
                if f.lower().endswith(".png"):
                    texture_cache[search_path].setdefault(f[:-4].lower(), os.path.join(root, f))
    return texture_cache[search_path].get(texname.lower())

# #####################################################
# Material
# #####################################################
def LoadSwShShader():
    if "SwSh-CharaDefaultShader" not in bpy.data.node_groups:
        if bpy.app.version >= (4, 2, 0) and not bpy.app.online_access:
            print("Online Access is disabled, using the local SwShShaderByPokefan531.blend")
        else:
            try:
                response = requests.get("https://raw.githubusercontent.com/ChicoEevee/Pokemon-Switch-V2-Model-Importer-Blender/master/SwShShaderByPokefan531.blend", stream=True, timeout=10)
                if response.status_code == 200:
                    with open(os.path.join(os.path.dirname(__file__), "SwShShaderByPokefan531.blend"), 'wb') as file:
                        file.write(response.content)
                else:
                    print("Could not download SwShShaderByPokefan531.blend, using the local one")
            except:
                print("Offline Mode")
        if not os.path.exists(os.path.join(os.path.dirname(__file__), "SwShShaderByPokefan531.blend")):
            print("SwShShaderByPokefan531.blend not found, using basic materials")
            return False
        with bpy.data.libraries.load(os.path.join(os.path.dirname(__file__), "SwShShaderByPokefan531.blend"), link=False) as (data_from, data_to):
            data_to.node_groups = data_from.node_groups
            if "SwSh Light Pointer" not in bpy.data.objects:
                data_to.objects = ["SwSh Light Pointer"]
        print('! Loaded SwSh shader blend file.')

    light_pointer = bpy.data.objects.get("SwSh Light Pointer")
    if light_pointer is None:
        light_pointer = bpy.data.objects.new("SwSh Light Pointer", None)
        light_pointer.empty_display_type = 'SINGLE_ARROW'
        light_pointer["LightR"] = 1.0
        light_pointer["LightG"] = 1.0
        light_pointer["LightB"] = 1.0
    if len(light_pointer.users_scene) == 0:
        light_pointer.rotation_euler = (radians(45), 0, 0) 
        bpy.context.scene.collection.objects.link(light_pointer)

    for node_group in bpy.data.node_groups:
        if node_group.animation_data:
            for driver in node_group.animation_data.drivers:
                for var in driver.driver.variables:
                    for target in var.targets:
                        target.id_type = 'OBJECT'
                        target.id = light_pointer
    return True

def GetUVNode(mat, uv_nodes, wrap_u, wrap_v, uv_scale=(1.0, 1.0), uv_translate=(0.0, 0.0)):
    if (wrap_u, wrap_v, uv_scale, uv_translate) in uv_nodes:
        return uv_nodes[(wrap_u, wrap_v, uv_scale, uv_translate)]
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    y = -400 * len(uv_nodes)
    uv_map = nodes.new("ShaderNodeUVMap")
    uv_map.uv_map = "UVMap1"
    uv_map.location = (-1700, y)
    uv_output = uv_map.outputs[0]
    # Pokemon textures use UV scale/translate (ColorUVScaleU = 2 for the mirrored half textures)
    if uv_scale != (1.0, 1.0) or uv_translate != (0.0, 0.0):
        uv_mapping = nodes.new("ShaderNodeMapping")
        uv_mapping.location = (-1500, y)
        uv_mapping.inputs['Location'].default_value = (uv_translate[0], uv_translate[1], 0.0)
        uv_mapping.inputs['Scale'].default_value = (uv_scale[0], uv_scale[1], 1.0)
        links.new(uv_map.outputs[0], uv_mapping.inputs[0])
        uv_output = uv_mapping.outputs[0]
    if wrap_u == WrapMode.Repeat and wrap_v == WrapMode.Repeat:
        uv_nodes[(wrap_u, wrap_v, uv_scale, uv_translate)] = uv_output
        return uv_output

    separate_xyz = nodes.new("ShaderNodeSeparateXYZ")
    separate_xyz.location = (-1300, y)
    combine_xyz = nodes.new("ShaderNodeCombineXYZ")
    combine_xyz.location = (-900, y)
    links.new(uv_output, separate_xyz.inputs[0])
    for axis, wrap in [(0, wrap_u), (1, wrap_v)]:
        if wrap == WrapMode.Mirror:
            mirror = nodes.new("ShaderNodeMath")
            mirror.operation = 'PINGPONG'
            mirror.inputs[1].default_value = 1.0
            mirror.location = (-1100, y - axis * 180)
            links.new(separate_xyz.outputs[axis], mirror.inputs[0])
            links.new(mirror.outputs[0], combine_xyz.inputs[axis])
        elif wrap == WrapMode.Clamp:
            clamp = nodes.new("ShaderNodeClamp")
            clamp.location = (-1100, y - axis * 180)
            links.new(separate_xyz.outputs[axis], clamp.inputs[0])
            links.new(clamp.outputs[0], combine_xyz.inputs[axis])
        else:
            links.new(separate_xyz.outputs[axis], combine_xyz.inputs[axis])
    uv_nodes[(wrap_u, wrap_v, uv_scale, uv_translate)] = combine_xyz.outputs[0]
    return combine_xyz.outputs[0]

def AddTexture(mat, textures, uv_nodes, filep, sampler, y, non_color=False, uv_scale=(1.0, 1.0), uv_translate=(0.0, 0.0)):
    if sampler not in textures:
        return None
    texname, wrap_u, wrap_v = textures[sampler]
    texture_path = FindTexture(filep, texname)
    if texture_path is None:
        print("Texture not found: " + texname + ".png")
        return None
    image_texture = mat.node_tree.nodes.new("ShaderNodeTexImage")
    image_texture.label = sampler
    image_texture.location = (-600, y)
    image_texture.image = bpy.data.images.load(texture_path, check_existing=True)
    if non_color:
        image_texture.image.colorspace_settings.name = "Non-Color"
    mat.node_tree.links.new(GetUVNode(mat, uv_nodes, wrap_u, wrap_v, uv_scale, uv_translate), image_texture.inputs[0])
    return image_texture

def CreateMaterial(material, mon, filep, use_swsh_shader):
    mat = bpy.data.materials.new(name=material.Name().decode("utf-8"))
    mat.use_nodes = True

    textures = {}
    for t in range(material.TextureMapsLength()):
        texmap = material.TextureMaps(t)
        texname = mon.TextureNames(texmap.Index()).decode("utf-8")
        wrap_u = WrapMode.Repeat
        wrap_v = WrapMode.Repeat
        if texmap.Params():
            wrap_u = texmap.Params().WrapModeX()
            wrap_v = texmap.Params().WrapModeY()
        textures[texmap.Sampler().decode("utf-8")] = (texname, wrap_u, wrap_v)

    if use_swsh_shader and "Poke" in material.ShaderGroup().decode("utf-8"):
        SetupSwShPokeMaterial(mat, material, textures, filep)
    elif use_swsh_shader:
        SetupSwShMaterial(mat, material, textures, filep)
    else:
        SetupBasicMaterial(mat, material, textures, filep)
    return mat

def SetupSwShMaterial(mat, material, textures, filep):
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    uv_nodes = {}
    nodes.remove(nodes.get('Principled BSDF'))
    output = nodes.get('Material Output')
    output.location = (700, 300)

    shadegroupnodes = nodes.new("ShaderNodeGroup")
    shadegroupnodes.node_tree = bpy.data.node_groups["SwSh-CharaDefaultShader"]
    shadegroupnodes.location = (350, 300)
    shadegroupnodes.width = 260
    links.new(shadegroupnodes.outputs[0], output.inputs['Surface'])


    normal_output = None
    if GetMatSwitch(material, "NormalMapEnable"):
        normal_image_texture = AddTexture(mat, textures, uv_nodes, filep, "NormalMapTex", -900, True)
        if normal_image_texture:
            normal_group = nodes.new("ShaderNodeGroup")
            normal_group.node_tree = bpy.data.node_groups["NOR Normalmap"]
            normal_group.location = (-300, -900)
            links.new(normal_image_texture.outputs[0], normal_group.inputs['NRM Texture'])
            normal_output = normal_group.outputs[0]
    if normal_output is None:
        geometry = nodes.new("ShaderNodeNewGeometry")
        geometry.location = (-300, -900)
        normal_output = geometry.outputs['Normal']
    links.new(normal_output, shadegroupnodes.inputs['NOR Normals'])

    if GetMatSwitch(material, "useColorTex"):
        alb_image_texture = AddTexture(mat, textures, uv_nodes, filep, "Col0Tex", 900)
        if alb_image_texture:
            links.new(alb_image_texture.outputs[0], shadegroupnodes.inputs['COL Texture'])
            links.new(alb_image_texture.outputs[1], shadegroupnodes.inputs['COL Alpha'])
            if blender_version < (4, 2, 0):
                mat.blend_method = 'HASHED'
    if GetMatSwitch(material, "UseCol0ColorChange") and "Col0ColChangeTex" in textures:
        if textures["Col0ColChangeTex"][0] != "chara_d_white":
            msk_image_texture = AddTexture(mat, textures, uv_nodes, filep, "Col0ColChangeTex", 600, True)
            if msk_image_texture:
                links.new(msk_image_texture.outputs[0], shadegroupnodes.inputs['MSK Texture'])
        if GetMatColor(material, "Col0SkinColor"):
            shadegroupnodes.inputs['ColSkinColor'].default_value = GetMatColor(material, "Col0SkinColor")
        if GetMatColor(material, "Col0PrimaryColor"):
            shadegroupnodes.inputs['ColPrimaryColor'].default_value = GetMatColor(material, "Col0PrimaryColor")
        if GetMatColor(material, "Col0SecondaryColor"):
            shadegroupnodes.inputs['ColSecondaryColor'].default_value = GetMatColor(material, "Col0SecondaryColor")

    if GetMatSwitch(material, "AmbientMapEnable"):
        amb_image_texture = AddTexture(mat, textures, uv_nodes, filep, "AmbientTex", 300, True)
        if amb_image_texture:
            links.new(amb_image_texture.outputs[0], shadegroupnodes.inputs['AMB Texture'])
    if GetMatColor(material, "ConstantColorSd0"):
        shadegroupnodes.inputs['ConstantColorSd0'].default_value = GetMatColor(material, "ConstantColorSd0")
    if GetMatColor(material, "DeepShadowColor"):
        shadegroupnodes.inputs['DeepShadowColor'].default_value = GetMatColor(material, "DeepShadowColor")

    if GetMatSwitch(material, "LightTableEnable") and "LightTblTex" in textures:
        texture_path = FindTexture(filep, textures["LightTblTex"][0])
        if texture_path:
            rotatable_normals = nodes.new("ShaderNodeGroup")
            rotatable_normals.node_tree = bpy.data.node_groups["Rotatable Normals"]
            rotatable_normals.location = (-1500, 0)
            separate_normal = nodes.new("ShaderNodeSeparateXYZ")
            separate_normal.location = (-1300, 0)
            n_dot_l = nodes.new("ShaderNodeMath")
            n_dot_l.operation = 'MULTIPLY_ADD'
            n_dot_l.inputs[1].default_value = 0.5
            n_dot_l.inputs[2].default_value = 0.5
            n_dot_l.location = (-1100, 0)
            lta_uv = nodes.new("ShaderNodeCombineXYZ")
            lta_uv.location = (-900, 0)
            lta_row = GetMatValue(material, "LightTblIndex") or 0.0
            lta_uv.inputs[1].default_value = 1.0 - (lta_row + 0.5) / lta_rows
            links.new(normal_output, rotatable_normals.inputs[0])
            links.new(rotatable_normals.outputs[0], separate_normal.inputs[0])
            links.new(separate_normal.outputs[2], n_dot_l.inputs[0])
            links.new(n_dot_l.outputs[0], lta_uv.inputs[0])

            lta_image_texture = nodes.new("ShaderNodeTexImage")
            lta_image_texture.label = "LightTblTex"
            lta_image_texture.location = (-600, 0)
            lta_image_texture.image = bpy.data.images.load(texture_path, check_existing=True)
            lta_image_texture.image.colorspace_settings.name = "Non-Color"
            lta_image_texture.extension = 'EXTEND'
            links.new(lta_uv.outputs[0], lta_image_texture.inputs[0])
            links.new(lta_image_texture.outputs[0], shadegroupnodes.inputs['LTA Texture'])
        else:
            print("Texture not found: " + textures["LightTblTex"][0] + ".png")

    if GetMatSwitch(material, "SpecularMapEnable"):
        spc_image_texture = AddTexture(mat, textures, uv_nodes, filep, "SpecularMap", -300, True)
        if spc_image_texture:
            links.new(spc_image_texture.outputs[0], shadegroupnodes.inputs['SPC Texture'])
            if GetMatSwitch(material, "UseRimMask_SpcMapAlpha"):
                links.new(spc_image_texture.outputs[1], shadegroupnodes.inputs['SPC Alpha (Rim)'])
    else:
        shadegroupnodes.inputs['SPC Texture'].default_value = (0.0, 0.0, 0.0, 1.0)
    if GetMatColor(material, "SpecularColor"):
        shadegroupnodes.inputs['SpecularColor'].default_value = GetMatColor(material, "SpecularColor")
    if GetMatValue(material, "SpecularPower") is not None:
        shadegroupnodes.inputs['SpecularPower'].default_value = GetMatValue(material, "SpecularPower")
    if GetMatValue(material, "SpecularScale") is not None:
        shadegroupnodes.inputs['SpecularScale'].default_value = GetMatValue(material, "SpecularScale")

    if GetMatColor(material, "RimColor"):
        shadegroupnodes.inputs['RimColor'].default_value = GetMatColor(material, "RimColor")
    if GetMatColor(material, "RimColorShadow"):
        shadegroupnodes.inputs['RimColorShadow'].default_value = GetMatColor(material, "RimColorShadow")
    if GetMatValue(material, "RimColorVal") is not None:
        shadegroupnodes.inputs['RinColorVal'].default_value = GetMatValue(material, "RimColorVal")
    if GetMatValue(material, "RimPower") is not None:
        shadegroupnodes.inputs['RimPower'].default_value = GetMatValue(material, "RimPower")
    if GetMatValue(material, "RimStrength") is not None:
        shadegroupnodes.inputs['RimScale'].default_value = GetMatValue(material, "RimStrength")

    if GetMatSwitch(material, "EmissionMaskUse"):
        emi_image_texture = AddTexture(mat, textures, uv_nodes, filep, "EmissionMaskTex", -600, True)
        if emi_image_texture:
            links.new(emi_image_texture.outputs[0], shadegroupnodes.inputs['EMI Texture'])
            shadegroupnodes.inputs['EmmissionMapVal'].default_value = GetMatValue(material, "EmissionMaskVal") or 1.0

    if GetMatValue(material, "SphereMapColorVal") and "SphereMapTex" in textures:
        texture_path = FindTexture(filep, textures["SphereMapTex"][0])
        if texture_path:
            env_group = nodes.new("ShaderNodeGroup")
            env_group.node_tree = bpy.data.node_groups["ENV (Sphere) Normalmap"]
            env_group.location = (-900, -1200)
            env_image_texture = nodes.new("ShaderNodeTexImage")
            env_image_texture.label = "SphereMapTex"
            env_image_texture.location = (-600, -1200)
            env_image_texture.image = bpy.data.images.load(texture_path, check_existing=True)
            links.new(normal_output, env_group.inputs[0])
            links.new(env_group.outputs[0], env_image_texture.inputs[0])
            links.new(env_image_texture.outputs[0], shadegroupnodes.inputs['ENV Texture'])
            shadegroupnodes.inputs['SphereMapColorVal'].default_value = GetMatValue(material, "SphereMapColorVal")
            if GetMatColor(material, "SphereMapColor"):
                shadegroupnodes.inputs['SphereMapColor'].default_value = GetMatColor(material, "SphereMapColor")

def SetupSwShPokeMaterial(mat, material, textures, filep):
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    uv_nodes = {}
    nodes.remove(nodes.get('Principled BSDF'))
    output = nodes.get('Material Output')
    output.location = (700, 300)

    shadegroupnodes = nodes.new("ShaderNodeGroup")
    shadegroupnodes.node_tree = bpy.data.node_groups["SwSh-PokeDefaultShader"]
    shadegroupnodes.location = (350, 300)
    shadegroupnodes.width = 260
    links.new(shadegroupnodes.outputs[0], output.inputs['Surface'])

    # Pokemon textures are half textures, ColorUVScaleU = 2 + mirror wrap makes the full body
    color_uv_scale = (GetMatValue(material, "ColorUVScaleU") or 1.0, GetMatValue(material, "ColorUVScaleV") or 1.0)
    # ColorBase is the eye offset (-0.5 on the eyes), without it the eyes come out mirrored
    color_uv_translate = ((GetMatValue(material, "ColorBaseU") or 0.0) + (GetMatValue(material, "ColorUVTranslateU") or 0.0), (GetMatValue(material, "ColorBaseV") or 0.0) + (GetMatValue(material, "ColorUVTranslateV") or 0.0))
    normal_uv_scale = (GetMatValue(material, "NormalMapUVScaleU") or 1.0, GetMatValue(material, "NormalMapUVScaleV") or 1.0)
    layer1_uv_scale = (GetMatValue(material, "Layer1UVScaleU") or 1.0, GetMatValue(material, "Layer1UVScaleV") or 1.0)
    layer1_uv_translate = (GetMatValue(material, "Layer1UVTranslateU") or 0.0, GetMatValue(material, "Layer1UVTranslateV") or 0.0)

    # Pokemon normal maps are object space, NPC/Pokemon = 1 uses the object space normal map node
    normal_output = None
    if GetMatSwitch(material, "NormalMapEnable"):
        normal_image_texture = AddTexture(mat, textures, uv_nodes, filep, "NormalMapTex", -900, True, normal_uv_scale)
        if normal_image_texture:
            normal_group = nodes.new("ShaderNodeGroup")
            normal_group.node_tree = bpy.data.node_groups["NOR Normalmap"]
            normal_group.location = (-300, -900)
            normal_group.inputs['NPC/Pokemon'].default_value = 1.0
            links.new(normal_image_texture.outputs[0], normal_group.inputs['NRM Texture'])
            normal_output = normal_group.outputs[0]
    if normal_output is None:
        geometry = nodes.new("ShaderNodeNewGeometry")
        geometry.location = (-300, -900)
        normal_output = geometry.outputs['Normal']
    links.new(normal_output, shadegroupnodes.inputs['NOR Normals'])

    if GetMatSwitch(material, "useColorTex"):
        alb_image_texture = AddTexture(mat, textures, uv_nodes, filep, "Col0Tex", 900, False, color_uv_scale, color_uv_translate)
        if alb_image_texture:
            links.new(alb_image_texture.outputs[0], shadegroupnodes.inputs['COL Texture'])
            links.new(alb_image_texture.outputs[1], shadegroupnodes.inputs['COL Alpha'])
            if blender_version < (4, 2, 0):
                mat.blend_method = 'HASHED'

    # Layer 1 (eye iris), COL alpha says where the layer shows
    if GetMatSwitch(material, "Layer1Enable"):
        lyc_image_texture = AddTexture(mat, textures, uv_nodes, filep, "LyCol0Tex", 600, False, layer1_uv_scale, layer1_uv_translate)
        if lyc_image_texture:
            links.new(lyc_image_texture.outputs[0], shadegroupnodes.inputs['LYC Texture'])
            shadegroupnodes.inputs['Layer1Enable'].default_value = 1.0
        if GetMatColor(material, "L1ConstantColorSd0"):
            shadegroupnodes.inputs['Layer1ConstantColorSd0'].default_value = GetMatColor(material, "L1ConstantColorSd0")
        if GetMatColor(material, "L1ConstantColorSd1"):
            shadegroupnodes.inputs['Layer1ConstantColorSd1'].default_value = GetMatColor(material, "L1ConstantColorSd1")
        if GetMatColor(material, "L1AddColor0"):
            shadegroupnodes.inputs['Layer1AddColor0'].default_value = GetMatColor(material, "L1AddColor0")
        if GetMatColor(material, "L1AddColor1"):
            shadegroupnodes.inputs['Layer1AddColor1'].default_value = GetMatColor(material, "L1AddColor1")
        if GetMatValue(material, "L1AddColor0Val") is not None:
            shadegroupnodes.inputs['Layer1AddColorVal'].default_value = GetMatValue(material, "L1AddColor0Val")

    if GetMatSwitch(material, "AmbientMapEnable"):
        amb_image_texture = AddTexture(mat, textures, uv_nodes, filep, "AmbientTex", 300, True, color_uv_scale, color_uv_translate)
        if amb_image_texture:
            links.new(amb_image_texture.outputs[0], shadegroupnodes.inputs['AMB Texture'])
    if GetMatColor(material, "ConstantColorSd0"):
        shadegroupnodes.inputs['ConstantColorSd0'].default_value = GetMatColor(material, "ConstantColorSd0")
    if GetMatColor(material, "ConstantColorSd1"):
        shadegroupnodes.inputs['ConstantColorSd1'].default_value = GetMatColor(material, "ConstantColorSd1")
    if GetMatColor(material, "DeepShadowColor"):
        shadegroupnodes.inputs['DeepShadowColor'].default_value = GetMatColor(material, "DeepShadowColor")
    if GetMatValue(material, "ColorLerpValue") is not None:
        shadegroupnodes.inputs['ColorLerpValue (Shiny)'].default_value = GetMatValue(material, "ColorLerpValue")

    if GetMatSwitch(material, "LightTableEnable") and "LightTblTex" in textures:
        texture_path = FindTexture(filep, textures["LightTblTex"][0])
        if texture_path:
            rotatable_normals = nodes.new("ShaderNodeGroup")
            rotatable_normals.node_tree = bpy.data.node_groups["Rotatable Normals"]
            rotatable_normals.location = (-1500, 0)
            separate_normal = nodes.new("ShaderNodeSeparateXYZ")
            separate_normal.location = (-1300, 0)
            n_dot_l = nodes.new("ShaderNodeMath")
            n_dot_l.operation = 'MULTIPLY_ADD'
            n_dot_l.inputs[1].default_value = 0.5
            n_dot_l.inputs[2].default_value = 0.5
            n_dot_l.location = (-1100, 0)
            lta_uv = nodes.new("ShaderNodeCombineXYZ")
            lta_uv.location = (-900, 0)
            lta_row = GetMatValue(material, "LightTblIndex") or 0.0
            lta_uv.inputs[1].default_value = 1.0 - (lta_row + 0.5) / lta_rows
            links.new(normal_output, rotatable_normals.inputs[0])
            links.new(rotatable_normals.outputs[0], separate_normal.inputs[0])
            links.new(separate_normal.outputs[2], n_dot_l.inputs[0])
            links.new(n_dot_l.outputs[0], lta_uv.inputs[0])

            lta_image_texture = nodes.new("ShaderNodeTexImage")
            lta_image_texture.label = "LightTblTex"
            lta_image_texture.location = (-600, 0)
            lta_image_texture.image = bpy.data.images.load(texture_path, check_existing=True)
            lta_image_texture.image.colorspace_settings.name = "Non-Color"
            lta_image_texture.extension = 'EXTEND'
            links.new(lta_uv.outputs[0], lta_image_texture.inputs[0])
            links.new(lta_image_texture.outputs[0], shadegroupnodes.inputs['LTA Texture'])
        else:
            print("Texture not found: " + textures["LightTblTex"][0] + ".png")

    if GetMatColor(material, "SpecularColor"):
        shadegroupnodes.inputs['SpecularColor'].default_value = GetMatColor(material, "SpecularColor")
    if GetMatValue(material, "SpecularPower") is not None:
        shadegroupnodes.inputs['SpecularPower'].default_value = GetMatValue(material, "SpecularPower")
    if GetMatValue(material, "SpecularScale") is not None:
        shadegroupnodes.inputs['SpecularScale'].default_value = GetMatValue(material, "SpecularScale")

    if GetMatColor(material, "RimColor"):
        shadegroupnodes.inputs['RimColor'].default_value = GetMatColor(material, "RimColor")
    if GetMatColor(material, "RimColorShadow"):
        shadegroupnodes.inputs['RimColorShadow'].default_value = GetMatColor(material, "RimColorShadow")
    if GetMatValue(material, "RimColorVal") is not None:
        shadegroupnodes.inputs['RinColorVal'].default_value = GetMatValue(material, "RimColorVal")
    if GetMatValue(material, "RimPower") is not None:
        shadegroupnodes.inputs['RimPower'].default_value = GetMatValue(material, "RimPower")
    if GetMatValue(material, "RimStrength") is not None:
        shadegroupnodes.inputs['RimScale'].default_value = GetMatValue(material, "RimStrength")

    if GetMatSwitch(material, "EmissionMaskUse"):
        emi_image_texture = AddTexture(mat, textures, uv_nodes, filep, "EmissionMaskTex", -600, True, color_uv_scale, color_uv_translate)
        if emi_image_texture:
            links.new(emi_image_texture.outputs[0], shadegroupnodes.inputs['EMI Texture'])
            shadegroupnodes.inputs['EmmissionMapVal'].default_value = GetMatValue(material, "EmissionMaskVal") or 1.0

    if GetMatSwitch(material, "SphereMapEnable") and "SphereMapTex" in textures:
        texture_path = FindTexture(filep, textures["SphereMapTex"][0])
        if texture_path:
            env_group = nodes.new("ShaderNodeGroup")
            env_group.node_tree = bpy.data.node_groups["ENV (Sphere) Normalmap"]
            env_group.location = (-900, -1200)
            env_image_texture = nodes.new("ShaderNodeTexImage")
            env_image_texture.label = "SphereMapTex"
            env_image_texture.location = (-600, -1200)
            env_image_texture.image = bpy.data.images.load(texture_path, check_existing=True)
            links.new(normal_output, env_group.inputs[0])
            links.new(env_group.outputs[0], env_image_texture.inputs[0])
            links.new(env_image_texture.outputs[0], shadegroupnodes.inputs['ENV Texture'])
            if GetMatValue(material, "SphereMapColorVal") is not None:
                shadegroupnodes.inputs['SphereMapColorVal'].default_value = GetMatValue(material, "SphereMapColorVal")
            if GetMatColor(material, "SphereMapColor"):
                shadegroupnodes.inputs['SphereMapColor'].default_value = GetMatColor(material, "SphereMapColor")

def SetupBasicMaterial(mat, material, textures, filep):
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    uv_nodes = {}
    shader = nodes.get('Principled BSDF')
    shader.location = (300, 300)
    shader.inputs['Roughness'].default_value = 0.6
    nodes.get('Material Output').location = (650, 300)

    ShaderNodeSeparateRGB = "ShaderNodeSeparateRGB"
    if blender_version >= (3, 3, 0):
        ShaderNodeSeparateRGB = "ShaderNodeSeparateColor"
    specular_input = 'Specular'
    emission_input = 'Emission'
    if blender_version[0] >= 4:
        specular_input = 'Specular IOR Level'
        emission_input = 'Emission Color'

    alb_image_texture = None
    if GetMatSwitch(material, "useColorTex"):
        alb_image_texture = AddTexture(mat, textures, uv_nodes, filep, "Col0Tex", 600)
        if alb_image_texture:
            links.new(alb_image_texture.outputs[0], shader.inputs['Base Color'])
            links.new(alb_image_texture.outputs[1], shader.inputs['Alpha'])
            if blender_version < (4, 2, 0):
                mat.blend_method = 'HASHED'

    if GetMatSwitch(material, "NormalMapEnable"):
        normal_image_texture = AddTexture(mat, textures, uv_nodes, filep, "NormalMapTex", 300, True)
        if normal_image_texture:
            normal_map = nodes.new("ShaderNodeNormalMap")
            normal_map.uv_map = "UVMap1"
            normal_map.location = (0, 300)
            links.new(normal_image_texture.outputs[0], normal_map.inputs['Color'])
            links.new(normal_map.outputs[0], shader.inputs['Normal'])

    if GetMatSwitch(material, "SpecularMapEnable"):
        specular_image_texture = AddTexture(mat, textures, uv_nodes, filep, "SpecularMap", 0, True)
        if specular_image_texture:
            separate_spc = nodes.new(ShaderNodeSeparateRGB)
            separate_spc.location = (0, 0)
            links.new(specular_image_texture.outputs[0], separate_spc.inputs[0])
            links.new(separate_spc.outputs[0], shader.inputs[specular_input])

    if alb_image_texture and GetMatSwitch(material, "EmissionMaskUse"):
        emission_image_texture = AddTexture(mat, textures, uv_nodes, filep, "EmissionMaskTex", -300, True)
        if emission_image_texture:
            separate_emi = nodes.new(ShaderNodeSeparateRGB)
            separate_emi.location = (-200, -300)
            emission_strength = nodes.new("ShaderNodeMath")
            emission_strength.operation = 'MULTIPLY'
            emission_strength.inputs[1].default_value = GetMatValue(material, "EmissionMaskVal") or 1.0
            emission_strength.location = (0, -300)
            links.new(emission_image_texture.outputs[0], separate_emi.inputs[0])
            links.new(separate_emi.outputs[0], emission_strength.inputs[0])
            links.new(alb_image_texture.outputs[0], shader.inputs[emission_input])
            links.new(emission_strength.outputs[0], shader.inputs['Emission Strength'])

def CreateMesh(name, mon, ind, mats, bone_id_map, armature_obj):
    print(bone_id_map)
    attribType = []
    alignStride = []
    totalStride = 0
    mesh = mon.Meshes(ind)

    # Attribute/format lookup
    ATTRIB_TYPES = {
        0: "POSITION",
        1: "NORMAL",
        2: "TANGENT",
        3: "UV1",
        4: "UV2",
        5: "UV3",
        6: "UV4",
        7: "COLOR1",
        8: "COLOR2",
        11: "BONE_IDS",
        12: "WEIGHTS",
        13: "BITANGENT",
    }
    BUFFER_FORMATS = {
        0: ("f", 4, False),   # Float (4 bytes)
        1: ("e", 2, False),   # Half-float (2 bytes)
        3: ("B", 1, False),   # Unsigned byte (raw)
        5: ("H", 2, False),   # Unsigned short
        8: ("B", 1, True),    # Unsigned byte normalized (0–1)
    }

    # Calculate strides
    for t in range(mesh.AttributesLength()):
        attrib = mesh.Attributes(t)
        attribType.append(attrib)
        stride = int(CalcStride(attrib.BufferFormat(), attrib.ElementCount()))
        alignStride.append(stride)
        totalStride += stride
        print("VertexType:", attrib.VertexType(), ATTRIB_TYPES.get(attrib.VertexType(), "UNKNOWN"))
        print("BufferFormat:", attrib.BufferFormat())
        print("ElementCount:", attrib.ElementCount())

    rawData = mesh.DataAsNumpy()
    print("Total bytes (%s): %d" % (name, len(rawData)))
    print("Total stride (%s): %d" % (name, totalStride))

    nmesh = bpy.data.meshes.new(name)

    vert_array = []
    normal_array = []
    cols = []
    b1_array = []
    w1_array = []
    face_array = []
    face_mat_id_array = []
    alpha_array = []
    uv_sets = {3: [], 4: [], 5: [], 6: []}   # UV1–UV4
    color_sets = {7: [], 8: []} 
    weight_array = []
    tangent_array = []

    for v in range(int(len(rawData) / totalStride)):
        baseOff = int(v * totalStride)
        offset = 0

        for i, attrib in enumerate(attribType):
            vtype = attrib.VertexType()
            fmt, size, normalize = BUFFER_FORMATS[attrib.BufferFormat()]
            count = attrib.ElementCount()
            length = size * count
            data = struct.unpack_from(f"<{count}{fmt}", rawData, baseOff + offset)

            if normalize:
                data = tuple(x / 255.0 for x in data)

            if vtype == 0:
                vert_array.append(tuple(data[:3]))
            elif vtype == 1:
                normal_array.append(tuple(data[:3]))
            elif vtype == 2:
                tangent_array.append(tuple(data[:3]))
            elif vtype in (3, 4, 5, 6):  # UV sets
                uv_sets[vtype].append(tuple(data[:2]))
            elif vtype in (7, 8):  # Colors
                color_sets[vtype].append(tuple(data))
                if len(data) > 3:
                    alpha_array.append(data[3])
                else:
                    alpha_array.append(1.0)
            elif vtype == 11:
                b1_array.append({
                    "bone1": data[0], "bone2": data[1], "bone3": data[2], "bone4": data[3]
                })
            elif vtype == 12:
                w1_array.append({
                    "weight1": data[0], "weight2": data[1], "weight3": data[2], "weight4": data[3]
                })
            elif vtype == 13:
                pass

            offset += length

    for b in range(len(w1_array)):
        w = {"boneids": [], "weights": []}
        maxweight = w1_array[b]["weight1"] +\
                    w1_array[b]["weight2"] +\
                    w1_array[b]["weight3"] +\
                    w1_array[b]["weight4"]

        if maxweight > 0:
            if (w1_array[b]["weight1"] > 0):
                w["boneids"].append(b1_array[b]["bone1"])
                w["weights"].append(w1_array[b]["weight1"])
            if (w1_array[b]["weight2"] > 0):
                w["boneids"].append(b1_array[b]["bone2"])
                w["weights"].append(w1_array[b]["weight2"])
            if (w1_array[b]["weight3"] > 0):
                w["boneids"].append(b1_array[b]["bone3"])
                w["weights"].append(w1_array[b]["weight3"])
            if (w1_array[b]["weight4"] > 0):
                w["boneids"].append(b1_array[b]["bone4"])
                w["weights"].append(w1_array[b]["weight4"])
        weight_array.append(w)

    print(weight_array)


    for poly in range(mesh.PolygonsLength()):
        polygon = mesh.Polygons(poly)
        matIdx = polygon.MaterialIndex()
        length = int(polygon.FacesLength())
        for i in range(0, length, 3):
            face_mat_id_array.append(matIdx)
            face_array.append((polygon.Faces(i), polygon.Faces(i + 1), polygon.Faces(i + 2)))


    nmesh.from_pydata(vert_array, [], face_array)
    nmesh.update()
    for p in nmesh.polygons:
        p.use_smooth = True

    new_object = bpy.data.objects.new(name, nmesh)
    bpy.context.collection.objects.link(new_object)

    for uv_type, uvs in uv_sets.items():
        if not uvs:
            continue
        layer_name = f"UVMap{uv_type - 2}"
        uv_layer = nmesh.uv_layers.new(name=layer_name)
        for face in nmesh.polygons:
            for vert_idx, loop_idx in zip(face.vertices, face.loop_indices):
                uv_layer.data[loop_idx].uv = uvs[vert_idx]

    for col_type, cols in color_sets.items():
        if not cols:
            continue
        layer_name = "Color" if col_type == 7 else "Color2"
        color_layer = new_object.data.vertex_colors.new(name=layer_name)
        new_object.data.vertex_colors.active = color_layer

        for poly in new_object.data.polygons:
            for v, vert in enumerate(poly.vertices):
                loop_index = poly.loop_indices[v]

                rgba = cols[vert]
                if len(rgba) == 4:
                    r, g, b, a = rgba
                else:
                    r, g, b, a = rgba[0], rgba[1], rgba[2], 1.0

                if a == 0:
                    a = 1.0

                color_layer.data[loop_index].color = (r / a, g / a, b / a, a)

    for i, vertex_weights in enumerate(weight_array):
        bi = []
        wv = []
        for bone_id, weight in zip(vertex_weights["boneids"], vertex_weights["weights"]):
            try:
                group_name = bone_id_map[bone_id]
                bi.append(group_name)
                wv.append(weight)
            except:
                continue
        for group_name, weight in zip(bi, wv):
            if group_name not in new_object.vertex_groups:
                new_object.vertex_groups.new(name=group_name)
            group = new_object.vertex_groups[group_name]
            group.add([i], weight, 'REPLACE')

    for mat in mats:
        new_object.data.materials.append(mat)
    for i, poly in enumerate(new_object.data.polygons):
        poly.material_index = face_mat_id_array[i]

    new_object.parent = armature_obj
    arm_mod = new_object.modifiers.new(name='Skeleton', type='ARMATURE')
    arm_mod.object = armature_obj

    if blender_version[0] < 3:
        new_object.data.use_auto_smooth = True

    if normal_array:
        new_object.data.normals_split_custom_set_from_vertices(normal_array)

    new_object.data.update()
            
def LoadModel(buf, filename, filep, use_swsh_shader=True):
    mon = Model.GetRootAsModel(buf, 0)
    
    # Create armature
    a, armature_obj = BuildArmature(mon, filename)
    
    # Create materials
    if use_swsh_shader:
        use_swsh_shader = LoadSwShShader()
    mats = []
    matLen = mon.MaterialsLength()
    for i in range(matLen):
        mats.append(CreateMaterial(mon.Materials(i), mon, filep, use_swsh_shader))
    
    # Create meshes
    for i in range(mon.MeshesLength()):
        CreateMesh(bpy.data.armatures[0].bones[mon.Groups(i).BoneIndex() - 1].name, mon, i, mats, a, armature_obj) #TODO: dont assume groups are in order by matIndex

    # Orient properly
    RotateObj(armature_obj, 90, 'X')
    
# #####################################################
# Main
# #####################################################
class ImportModel():
    def load( operator, context ):
        for f in enumerate(operator.files):
            fpath = operator.directory + f[1].name
            print("Loading " + fpath)
            
            buf = open(fpath, 'rb').read()
            buf = bytearray(buf)
            LoadModel(buf, f[1].name, operator.directory, operator.use_swsh_shader)
            bpy.ops.object.delete()
            
            return {"FINISHED"}