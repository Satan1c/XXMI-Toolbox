"""The fitting code's public names, each defined in the module of its concern."""

from .follow import follow_pairs
from .joints import fit
from .pairing import pair_bones
from .placement import lowest, move, stand_on_floor
from .scale import GAME_SCALE_KEY, arm_targets, game_scale
from .shapekey import FIT_KEY, apply_fit
from .skeleton import skeleton
from .surface import check_surface, fit_surface

__all__ = [
	"FIT_KEY",
	"GAME_SCALE_KEY",
	"apply_fit",
	"arm_targets",
	"check_surface",
	"fit",
	"fit_surface",
	"follow_pairs",
	"game_scale",
	"lowest",
	"move",
	"pair_bones",
	"skeleton",
	"stand_on_floor",
]
