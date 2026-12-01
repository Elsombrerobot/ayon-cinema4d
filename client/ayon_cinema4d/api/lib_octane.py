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
    "save_beauty": (
        "SET_PASSES_SAVEBEAUTY",
        "SET_PASSES_SAVE_BEAUTY",
        "SET_PASSES_BEAUTY",
        "SET_PASSES_BEAUTY_SAVE",
    ),
    "denoised_beauty": (
        "SET_PASSES_BEAUTY_DENOISER2",
        "SET_PASSES_BEAUTY_DENOISER",
        "SET_PASSES_DENOISED_BEAUTY",
        "SET_PASSES_DENOISE_BEAUTY",
    ),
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


def set_octane_param_value(video_post, name, value):
    """Set an Octane parameter value.

    Arguments:
        video_post (c4d.documents.BaseVideoPost): Octane video post.
        name (str): Logical parameter name from `_OCTANE_PARAM_NAMES`.
        value (Any): Value to assign.

    Returns:
        bool: True when the parameter was set.

    """
    param_id = get_octane_param_id(name)
    if param_id is None:
        return False

    try:
        video_post[param_id] = value
        return True
    except (AttributeError, KeyError, TypeError, RuntimeError):
        return False


def ensure_octane_video_post(render_data):
    """Return the Octane video post, creating it when missing.

    Arguments:
        render_data (c4d.documents.RenderData): Render data to update.

    Returns:
        Optional[c4d.documents.BaseVideoPost]: The Octane video post, or None
            when it could not be created.

    """
    video_post = get_octane_video_post(render_data)
    if video_post is not None:
        return video_post

    try:
        video_post = c4d.documents.BaseVideoPost(OCTANE_VIDEO_POST_ID)
        if video_post is None:
            return None

        insert_last = getattr(render_data, "InsertVideoPostLast", None)
        if insert_last is not None:
            insert_last(video_post)
        else:
            render_data.InsertVideoPost(video_post)
        return video_post
    except (AttributeError, KeyError, TypeError, RuntimeError):
        return None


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


def get_octane_format_value(video_post, label_token):
    """Return the Octane format value whose label contains `label_token`.

    Arguments:
        video_post (c4d.documents.BaseVideoPost): Octane video post.
        label_token (str): Case-insensitive label fragment, e.g. "PNG".

    Returns:
        Optional[int]: The matching cycle value, or None when not found.

    """
    param_id = get_octane_param_id("fileformat")
    if param_id is None:
        return None

    cycle = _get_cycle_container(video_post, param_id)
    if cycle is None:
        return None

    token = label_token.upper()
    for value, label in cycle:
        if token in str(label).upper():
            return value
    return None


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
    cycle = _get_cycle_container(video_post, param_id)
    if cycle is None:
        return None

    try:
        return cycle.GetString(value) or None
    except (AttributeError, KeyError, TypeError, RuntimeError):
        return None


def _get_cycle_container(video_post, param_id):
    """Return the cycle container for a parameter, or None."""
    try:
        description = video_post.GetDescription(c4d.DESCFLAGS_DESC_0)
        desc_id = c4d.DescID(c4d.DescLevel(param_id))
        param_desc = description.GetParameterI(desc_id)
        return param_desc[c4d.DESC_CYCLE]
    except (AttributeError, KeyError, TypeError, RuntimeError):
        return None
