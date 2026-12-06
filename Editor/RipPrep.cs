using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;
using UnityEditor;
using UnityEditor.Animations;
using UnityEngine;
using UnityEngine.Animations;
using VRC.SDK3.Avatars.Components;
using LT = VRC.SDK3.Avatars.Components.VRCAvatarDescriptor.AnimLayerType;

namespace LunaTools
{
    public static class RipPrep
    {
        const string GoLoco = "Packages/gogoloco/Runtime/GoGo/GoLoco/";
        const string Hands = "Packages/com.vrchat.avatars/Samples/AV3 Demo Assets/Animation/Controllers/vrc_AvatarV3HandsLayer.controller";
        const string HandsMask = "Packages/com.vrchat.avatars/Samples/AV3 Demo Assets/Animation/Masks/vrc_HandsOnly.mask";
        const string EmptyClipPath = "Assets/LunaTools/LT_Empty.anim";
        const string HashPrefix = "blendShape.path_0x";

        [MenuItem("Tools/Luna Tools/Rip Prep (selected avatar)")]
        static void Menu()
        {
            var go = Selection.activeGameObject;
            var d = go ? go.GetComponentInParent<VRCAvatarDescriptor>() : null;
            if (!d)
            {
                EditorUtility.DisplayDialog("Luna Tools", "Select an avatar root (with a VRC Avatar Descriptor).", "OK");
                return;
            }
            var report = Run(d);
            Debug.Log(report);
            EditorUtility.DisplayDialog("Luna Tools - Rip Prep", report.Length > 1500 ? report.Substring(0, 1500) + "\n..." : report, "OK");
        }

        public static string Run(VRCAvatarDescriptor d)
        {
            var r = new StringBuilder("Luna Tools Rip Prep: " + d.name + "\n");
            Undo.RegisterCompleteObjectUndo(d, "Luna Tools Rip Prep");
            FixHashedBlendshapes(d, r);
            SetupLayers(d, r);
            ConvertConstraints(d, r);
            FillEmptyStates(d, r);
            EditorUtility.SetDirty(d);
            AssetDatabase.SaveAssets();
            return r.ToString();
        }

        public static IEnumerable<AnimatorController> Controllers(VRCAvatarDescriptor d)
        {
            return d.baseAnimationLayers.Concat(d.specialAnimationLayers)
                .Where(l => !l.isDefault && l.animatorController)
                .Select(l => l.animatorController as AnimatorController)
                .Where(c => c && IsProjectAsset(c))
                .Distinct();
        }

        static bool IsProjectAsset(UnityEngine.Object o)
        {
            return AssetDatabase.GetAssetPath(o).StartsWith("Assets/");
        }

        static IEnumerable<AnimatorState> States(AnimatorStateMachine sm)
        {
            foreach (var s in sm.states) yield return s.state;
            foreach (var c in sm.stateMachines)
                foreach (var s in States(c.stateMachine)) yield return s;
        }

        static readonly uint[] CrcTable = Enumerable.Range(0, 256).Select(n =>
        {
            uint c = (uint)n;
            for (int k = 0; k < 8; k++) c = (c & 1) != 0 ? 0xEDB88320u ^ (c >> 1) : c >> 1;
            return c;
        }).ToArray();

        public static uint Crc32(string s)
        {
            uint c = 0xFFFFFFFFu;
            foreach (var b in Encoding.UTF8.GetBytes(s)) c = CrcTable[(c ^ b) & 0xFF] ^ (c >> 8);
            return c ^ 0xFFFFFFFFu;
        }

        static void FixHashedBlendshapes(VRCAvatarDescriptor d, StringBuilder r)
        {
            var byHash = new Dictionary<uint, string>();
            foreach (var smr in d.GetComponentsInChildren<SkinnedMeshRenderer>(true))
            {
                var m = smr.sharedMesh;
                if (!m) continue;
                for (int i = 0; i < m.blendShapeCount; i++)
                {
                    var n = m.GetBlendShapeName(i);
                    byHash[Crc32(n)] = n;
                    byHash[Crc32("blendShape." + n)] = n;
                }
            }

            int fixedCount = 0, clipCount = 0;
            var unknown = new HashSet<string>();
            var seen = new HashSet<AnimationClip>();
            foreach (var ctrl in Controllers(d))
                foreach (var clip in ctrl.animationClips)
                {
                    if (!clip || !seen.Add(clip) || !IsProjectAsset(clip)) continue;
                    bool touched = false;
                    foreach (var b in AnimationUtility.GetCurveBindings(clip))
                    {
                        if (!b.propertyName.StartsWith(HashPrefix)) continue;
                        var hex = b.propertyName.Substring(HashPrefix.Length).Split('_')[0];
                        uint h;
                        string name;
                        if (!uint.TryParse(hex, NumberStyles.HexNumber, null, out h) || !byHash.TryGetValue(h, out name))
                        {
                            unknown.Add(b.propertyName);
                            continue;
                        }
                        var curve = AnimationUtility.GetEditorCurve(clip, b);
                        var nb = b;
                        nb.propertyName = "blendShape." + name;
                        AnimationUtility.SetEditorCurve(clip, b, null);
                        AnimationUtility.SetEditorCurve(clip, nb, curve);
                        fixedCount++;
                        touched = true;
                    }
                    if (!touched) continue;
                    clipCount++;
                    EditorUtility.SetDirty(clip);
                }
            r.AppendLine("1. hashed blendshapes: fixed " + fixedCount + " bindings in " + clipCount + " clips"
                + (unknown.Count > 0 ? ", unresolved " + unknown.Count : ""));
        }

        static void SetupLayers(VRCAvatarDescriptor d, StringBuilder r)
        {
            d.customizeAnimationLayers = true;
            var fx = d.baseAnimationLayers.FirstOrDefault(l => l.type == LT.FX).animatorController as AnimatorController;
            var fxStates = fx ? fx.layers.SelectMany(l => States(l.stateMachine)).ToList() : new List<AnimatorState>();
            bool wd = fxStates.Count == 0 || fxStates.Count(s => s.writeDefaultValues) * 2 >= fxStates.Count;
            string variant = wd ? "ControllersWD/GoLoco{0}WD.controller" : "Controllers/GoLoco{0}.controller";

            r.AppendLine("2. layers (FX is mostly WD " + (wd ? "on" : "off") + "):");
            d.baseAnimationLayers = Fill(d.baseAnimationLayers, LT.Base, GoLoco + string.Format(variant, "Base"), r);
            d.baseAnimationLayers = Fill(d.baseAnimationLayers, LT.Gesture, Hands, r);
            d.baseAnimationLayers = Fill(d.baseAnimationLayers, LT.Action, GoLoco + string.Format(variant, "Action"), r);
            d.specialAnimationLayers = Fill(d.specialAnimationLayers, LT.Sitting, GoLoco + string.Format(variant, "Sitting"), r);

            var gesture = d.baseAnimationLayers.FirstOrDefault(l => l.type == LT.Gesture).animatorController as AnimatorController;
            if (gesture && gesture.layers.Length > 0 && !gesture.layers[0].avatarMask && IsProjectAsset(gesture))
            {
                var layers = gesture.layers;
                layers[0].avatarMask = AssetDatabase.LoadAssetAtPath<AvatarMask>(HandsMask);
                gesture.layers = layers;
                EditorUtility.SetDirty(gesture);
                r.AppendLine("   Gesture layer 0 had no mask -> vrc_HandsOnly");
            }

            foreach (var l in d.baseAnimationLayers.Concat(d.specialAnimationLayers))
                r.AppendLine("   " + l.type + " = " + (l.isDefault || !l.animatorController ? "(default)" : l.animatorController.name));
        }

        static VRCAvatarDescriptor.CustomAnimLayer[] Fill(VRCAvatarDescriptor.CustomAnimLayer[] layers, LT type, string path, StringBuilder r)
        {
            int i = Array.FindIndex(layers, l => l.type == type);
            if (i < 0)
            {
                r.AppendLine("   ! descriptor has no " + type + " slot");
                return layers;
            }
            if (!layers[i].isDefault && layers[i].animatorController) return layers;
            var c = AssetDatabase.LoadAssetAtPath<RuntimeAnimatorController>(path);
            if (!c)
            {
                r.AppendLine("   ! missing " + path);
                return layers;
            }
            layers[i].isDefault = false;
            layers[i].isEnabled = true;
            layers[i].animatorController = c;
            r.AppendLine("   set " + type + " -> " + c.name);
            return layers;
        }

        static void ConvertConstraints(VRCAvatarDescriptor d, StringBuilder r)
        {
            int n = d.GetComponentsInChildren<IConstraint>(true).Length;
            if (n == 0)
            {
                r.AppendLine("3. constraints: none");
                return;
            }
            var t = AppDomain.CurrentDomain.GetAssemblies()
                .Select(a => a.GetType("nadena.dev.modular_avatar.core.ModularAvatarConvertConstraints"))
                .FirstOrDefault(x => x != null);
            if (t == null)
            {
                r.AppendLine("3. constraints: " + n + " Unity constraints, Modular Avatar not installed");
                return;
            }
            if (!d.GetComponent(t)) Undo.AddComponent(d.gameObject, t);
            r.AppendLine("3. constraints: " + n + " Unity constraints -> MA Convert Constraints on root");
        }

        static void FillEmptyStates(VRCAvatarDescriptor d, StringBuilder r)
        {
            int n = 0;
            foreach (var ctrl in Controllers(d))
                foreach (var layer in ctrl.layers)
                    foreach (var s in States(layer.stateMachine))
                    {
                        if (s.motion || s.writeDefaultValues) continue;
                        s.motion = EmptyClip();
                        n++;
                        EditorUtility.SetDirty(ctrl);
                    }
            r.AppendLine("4. empty WD-off states filled: " + n);
        }

        public static AnimationClip EmptyClip()
        {
            var c = AssetDatabase.LoadAssetAtPath<AnimationClip>(EmptyClipPath);
            if (c) return c;
            if (!AssetDatabase.IsValidFolder("Assets/LunaTools")) AssetDatabase.CreateFolder("Assets", "LunaTools");
            c = new AnimationClip { name = "LT_Empty" };
            c.SetCurve("__LunaToolsEmpty", typeof(GameObject), "m_IsActive", AnimationCurve.Constant(0, 1f / 60f, 0));
            AssetDatabase.CreateAsset(c, EmptyClipPath);
            return c;
        }
    }
}
