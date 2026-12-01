"""Helpers for the optional Octane renderer integration."""

import c4d


OCTANE_RENDER_ENGINE_ID = 1029525
OCTANE_VIDEO_POST_ID = OCTANE_RENDER_ENGINE_ID

# Octane exposes these parameter IDs through the c4d module when the plugin is
# loaded. Access them lazily because Octane is optional.
_OCTANE_PARAM_NAMES = {
    "enabled": ("SET_PASSES_ENABLED",),
    "savepath": ("SET_PASSES_SAVEPATH",),
    "fileformat": ("SET_PASSES_FILEFORMAT",),
    "folders": ("SET_PASSES_MAKEFOLDER",),
    "multilayer": (
        "SET_PASSES_MULTILAYER",
        "SET_PASSES_MULTILAYER_FILE",
        "SET_PASSES_MULTILAYERFILE",
        "SET_PASSES_MULTI_LAYER",
        "SET_PASSES_SAVEONEFILE",
        "SET_PASSES_SAVE_ONE_FILE",
    ),
}

_MULTILAYER_FORMAT_TOKENS = ("EXR", "TIFF", "PSD")
_OTHER_FORMAT_TOKENS = (
    "JPG",
    "JPEG",
    "PNG",
    "TGA",
    "PSB",
    "BMP",
    "HDR",
)


def get_octane_video_post(render_data):
    """Return the Octane video post from render data, or None.

    Arguments:
        render_data (c4d.documents.RenderData): Render data to inspect.

    Returns:
        Optional[c4d.documents.BaseVideoPost]: The Octane video post.

    """
    video_post = render_data.GetFirstVideoPost()
    while video_post:
        if video_post.GetType() == OCTANE_VIDEO_POST_ID:
            return video_post
        video_post = video_post.GetNext()
    return None


def get_octane_param_id(name):
    """Return an Octane parameter ID exposed by the c4d module.

    Arguments:
        name (str): Logical parameter name from `_OCTANE_PARAM_NAMES`.

    Returns:
        Optional[int]: The parameter ID, or None when unavailable.

    """
    for symbol in _OCTANE_PARAM_NAMES[name]:
        param_id = getattr(c4d, symbol, None)
        if param_id is not None:
            return param_id
    return None


def get_octane_param_value(video_post, name):
    """Return whether an Octane parameter exists and its current value.

    Arguments:
        video_post (c4d.documents.BaseVideoPost): Octane video post.
        name (str): Logical parameter name from `_OCTANE_PARAM_NAMES`.

    Returns:
        tuple[bool, Any]: `(found, value)` where `found` is False when the
            parameter is unavailable.

    """
    param_id = get_octane_param_id(name)
    if param_id is None:
        return False, None

    try:
        return True, video_post[param_id]
    except (AttributeError, KeyError, TypeError, RuntimeError):
        return False, None


def get_octane_file_format(video_post):
    """Return the selected Octane file format value and label.

    Arguments:
        video_post (c4d.documents.BaseVideoPost): Octane video post.

    Returns:
        tuple[Optional[int], Optional[str]]: Raw format value and display
            label. The label is None when it cannot be resolved.

    """
    found, value = get_octane_param_value(video_post, "fileformat")
    if not found:
        return None, None

    param_id = get_octane_param_id("fileformat")
    label = _get_cycle_label(video_post, param_id, value)
    return value, label


def format_supports_multilayer(format_name):
    """Return whether an Octane format supports multilayer files.

    Arguments:
        format_name (Optional[str]): Octane file format display label.

    Returns:
        Optional[bool]: True/False when known, None when the format is
            unrecognized.

    """
    if not format_name:
        return None

    normalized = format_name.upper()
    if any(token in normalized for token in _MULTILAYER_FORMAT_TOKENS):
        return True
    if any(token in normalized for token in _OTHER_FORMAT_TOKENS):
        return False
    return None


def _get_cycle_label(video_post, param_id, value):
    """Return the display label for a cycle parameter value."""
    try:
        description = video_post.GetDescription(c4d.DESCFLAGS_DESC_0)
        desc_id = c4d.DescID(c4d.DescLevel(param_id))
        param_desc = description.GetParameterI(desc_id)
        cycle = param_desc[c4d.DESC_CYCLE]
        return cycle.GetString(value) or None
    except (AttributeError, KeyError, TypeError, RuntimeError):
        return None
