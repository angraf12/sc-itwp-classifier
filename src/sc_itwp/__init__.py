"""SC-ITWp classifier: rule-based SC-ITWp levels from sagittal ankle kinematics and kinetics."""
from .classifier import LEVELS, RULE_SET_VERSION, Cfg, classify, classify_detail
from .limb import modal_level
from .norms import build_norms, load_norms

__version__ = "1.0.0"

__all__ = ["LEVELS", "RULE_SET_VERSION", "Cfg", "classify", "classify_detail", "modal_level",
           "build_norms", "load_norms", "__version__"]
