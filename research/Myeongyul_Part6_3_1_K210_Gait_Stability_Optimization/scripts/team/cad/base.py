"""PhoneBot reference geometry: load the vendor STEP once, split it into part
groups, move it into the design frame and cache each group as a BREP file.

Design frame (used by every other module):
  origin  on the ground, directly under the torso-yaw axis
  +Z      up (height above ground, mm)
  +X      robot's left/right lateral axis (symmetric about X = 0)
  -Y      robot's front (the side the phone faced on the original PhoneBot)
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from types import MappingProxyType

import cadquery as cq
from OCP.BRep import BRep_Builder
from OCP.BRepTools import BRepTools
from OCP.gp import gp_Trsf, gp_Vec
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_Label, TDF_LabelSequence
from OCP.TDocStd import TDocStd_Document
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS_Compound, TopoDS_Shape
from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ShapeTool

ROOT = Path(__file__).resolve().parents[1]
STEP_PATH = ROOT / "vendor" / "phonebot" / "PhoneBot_Asm.step"
CACHE_DIR = ROOT / "cache"

# Height of the STEP origin above the sole plane (measured: min Z of the assembly).
GROUND_OFFSET_MM = 295.25

PRINTED = frozenset({
    "Foot", "LowerLegLink", "UpperLegLink", "HipBracket", "PelvisBottom", "PelvisTop",
    "MotorConnection", "IdlerServoBracket",
})
BODY_KEEP = MappingProxyType({"TorsoBase": "torso_base", "Zeee 3S Shorty Battery": "battery"})
BODY_PHONE = frozenset({"Phone", "PhoneMount"})
BODY_PREFIX = MappingProxyType({"ROBOTIS_U2D2_Power_Hub_Board": "phb", "ROBOTIS_U2D2-1": "u2d2"})
GROUPS = ("printed", "servo", "fastener", "bearing", "torso_base", "battery", "phb", "u2d2",
          "orig_upper", "orig_phone")


def classify(path: list[str]) -> str:
    """Map an assembly path (names from root to leaf) to a part group."""
    leaf = path[-1]
    in_body = len(path) > 1 and path[1].startswith("Body_Asm")
    if in_body:
        if leaf in BODY_KEEP:
            return BODY_KEEP[leaf]
        for prefix, group in BODY_PREFIX.items():
            if leaf.startswith(prefix):
                return group
        return "orig_phone" if leaf in BODY_PHONE else "orig_upper"
    if leaf == "NONE":
        return "servo"
    if leaf in PRINTED:
        return "printed"
    if leaf.startswith("Part ") or leaf.startswith("5909K76"):
        return "bearing"
    return "fastener"


def _name(label: TDF_Label) -> str:
    attr = TDataStd_Name()
    if label.FindAttribute(TDataStd_Name.GetID_s(), attr):
        return attr.Get().ToExtString()
    return ""


def _walk(label: TDF_Label, loc: TopLoc_Location, path: list[str], out: list) -> None:
    target = label
    if XCAFDoc_ShapeTool.IsReference_s(label):
        ref = TDF_Label()
        XCAFDoc_ShapeTool.GetReferredShape_s(label, ref)
        loc = loc.Multiplied(XCAFDoc_ShapeTool.GetLocation_s(label))
        target = ref
    here = path + [_name(target) or _name(label)]
    if XCAFDoc_ShapeTool.IsAssembly_s(target):
        comps = TDF_LabelSequence()
        XCAFDoc_ShapeTool.GetComponents_s(target, comps, False)
        for i in range(1, comps.Length() + 1):
            _walk(comps.Value(i), loc, here, out)
        return
    out.append((here, XCAFDoc_ShapeTool.GetShape_s(target).Moved(loc)))


def read_leaves(step_path: Path = STEP_PATH) -> list[tuple[list[str], TopoDS_Shape]]:
    """Return every leaf solid of the STEP assembly with its global placement."""
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    if reader.ReadFile(str(step_path)) != IFSelect_RetDone:
        raise RuntimeError(f"cannot read STEP file: {step_path}")
    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    if not reader.Transfer(doc):
        raise RuntimeError(f"cannot transfer STEP file: {step_path}")
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    roots = TDF_LabelSequence()
    tool.GetFreeShapes(roots)
    leaves: list = []
    for i in range(1, roots.Length() + 1):
        _walk(roots.Value(i), TopLoc_Location(), [], leaves)
    return leaves


def build_cache(step_path: Path = STEP_PATH, cache_dir: Path = CACHE_DIR) -> dict[str, int]:
    """Split the STEP into groups, lift it onto the ground plane and write BREPs."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    lift = gp_Trsf()
    lift.SetTranslation(gp_Vec(0.0, 0.0, GROUND_OFFSET_MM))
    lift_loc = TopLoc_Location(lift)
    builder = BRep_Builder()
    compounds: dict[str, TopoDS_Compound] = {}
    counts = {group: 0 for group in GROUPS}
    for group in GROUPS:
        compounds[group] = TopoDS_Compound()
        builder.MakeCompound(compounds[group])
    for path, shape in read_leaves(step_path):
        group = classify(path)
        builder.Add(compounds[group], shape.Moved(lift_loc))
        counts[group] += 1
    for group, compound in compounds.items():
        BRepTools.Write_s(compound, str(cache_dir / f"base_{group}.brep"))
    (cache_dir / "base_manifest.json").write_text(json.dumps(counts, indent=1), encoding="utf-8")
    return counts


def load_group(group: str, cache_dir: Path = CACHE_DIR) -> cq.Shape:
    """Load one cached part group as a CadQuery shape (design frame, mm)."""
    path = cache_dir / f"base_{group}.brep"
    if not path.exists():
        raise FileNotFoundError(f"{path} missing - run `python -m cad.base` first")
    shape = TopoDS_Shape()
    if not BRepTools.Read_s(shape, str(path), BRep_Builder()):
        raise RuntimeError(f"cannot read cached BREP: {path}")
    return cq.Shape.cast(shape)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for name, count in build_cache().items():
        logging.getLogger(__name__).info("%-12s %5d parts", name, count)
