"""Helpers for the optional Octane renderer integration."""

import logging

import c4d


log = logging.getLogger(__name__)


OCTANE_RENDER_ENGINE_ID = 1029525
OCTANE_VIDEO_POST_ID = OCTANE_RENDER_ENGINE_ID

# Octane writes frame numbers padded to four digits, independent of the
# Cinema 4D Save name format.
OCTANE_FRAME_PADDING = 4
DEFAULT_OCTANE_FRAME_SEPARATOR = "_"

# Octane format labels are resolved from the cycle parameter because the
# renderer does not expose the file extension directly.
_FORMAT_EXTENSIONS = {
    "PSB": ".psb",
    "PSD": ".psd",
    "TIFF": ".tif",
    "TIF": ".tif",
    "JPEG": ".jpg",
    "JPG": ".jpg",
    "PNG": ".png",
    "TGA": ".tga",
    "EXR": ".exr",
}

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
    "main_denoised_beauty": ("VP_USE_DENOISED_BEAUTY",),
    "multilayer": (
        "SET_PASSES_MULTILAYER",
        "SET_PASSES_MULTILAYER_FILE",
        "SET_PASSES_MULTILAYERFILE",
        "SET_PASSES_MULTI_LAYER",
        "SET_PASSES_SAVEONEFILE",
        "SET_PASSES_SAVE_ONE_FILE",
    ),
    "separator": (
        "SET_PASSES_SEPARATOR",
        "SET_PASSES_SEPERATOR",
        "SET_PASSES_FRAME_SEPARATOR",
        "SET_PASSES_FRAMESEPARATOR",
    ),
}

# Parameter symbols differ between Octane releases. For the parameters that
# matter for output collection, resolve them by their description label first.
_OCTANE_PARAM_LABELS = {
    "save_beauty": {
        "required_all": ("beauty",),
        "excluded": ("denois",),
        "preferred": ("save",),
    },
    "denoised_beauty": {
        "required_all": ("denois",),
        "preferred": ("beauty",),
    },
    "multilayer": {
        "required_all": ("multilayer",),
    },
    "separator": {
        "required_any": ("separator", "seperator"),
    },
}

_DISCOVERY_FIRST = {
    "save_beauty",
    "separator",
}

_DIAGNOSTIC_TOKENS = (
    "beaut",
    "save",
    "denois",
    "pass",
    "aov",
    "multi",
    "separ",
    "folder",
)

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
    for symbol in _OCTANE_PARAM_NAMES.get(name, ()):
        param_id = getattr(c4d, symbol, None)
        if param_id is not None:
            return param_id
    return None


def _normalize_octane_label(label):
    """Return a lowercase label without spaces or punctuation."""
    return "".join(
        char for char in str(label).lower() if char.isalnum()
    )


def find_octane_param_id(video_post, name):
    """Return a parameter ID resolved from the video post description.

    Octane does not expose all Render AOV Group parameters through stable
    symbols. This matches the description label instead, e.g. "Save Beauty".

    Arguments:
        video_post (c4d.documents.BaseVideoPost): Octane video post.
        name (str): Logical parameter name from `_OCTANE_PARAM_LABELS`.

    Returns:
        Optional[int]: The matching parameter ID, or None.

    """
    rule = _OCTANE_PARAM_LABELS.get(name)
    if not rule:
        return None

    try:
        description = video_post.GetDescription(c4d.DESCFLAGS_DESC_0)
    except (AttributeError, KeyError, TypeError, RuntimeError):
        return None

    custom_gui_bool = getattr(c4d, "CUSTOMGUI_BOOL", None)
    best_id = None
    best_score = -1
    best_label = None
    labels = []
    for base_container, desc_id, group_id in description:
        try:
            if desc_id[1].dtype == c4d.DTYPE_GROUP:
                continue
        except (AttributeError, IndexError, KeyError, TypeError):
            pass

        label = None
        for label_key in (
            c4d.DESC_NAME,
            getattr(c4d, "DESC_SHORT_NAME", None),
        ):
            if label_key is None:
                continue
            try:
                label = base_container[label_key]
            except (AttributeError, KeyError, TypeError, RuntimeError):
                label = None
            if label:
                break
        if not label:
            continue

        group_label = ""
        try:
            if group_id:
                group_desc = description.GetParameterI(group_id)
                group_label = group_desc[c4d.DESC_NAME] or ""
        except (AttributeError, KeyError, TypeError, RuntimeError):
            group_label = ""

        search_text = _normalize_octane_label(
            f"{group_label} {label}"
        )
        labels.append(str(label))

        required_all = rule.get("required_all", ())
        if not all(token in search_text for token in required_all):
            continue
        required_any = rule.get("required_any", ())
        if required_any and not any(
            token in search_text for token in required_any
        ):
            continue
        if any(
            token in search_text for token in rule.get("excluded", ())
        ):
            continue

        score = 0
        for token in rule.get("preferred", ()):
            if token in search_text:
                score += 2

        try:
            custom_gui = base_container[c4d.DESC_CUSTOMGUI]
        except (AttributeError, KeyError, TypeError, RuntimeError):
            custom_gui = None
        if custom_gui_bool is not None and custom_gui == custom_gui_bool:
            score += 1

        if score > best_score:
            best_score = score
            best_id = desc_id[0].id
            best_label = label

    if best_id is None:
        candidates = [
            label for label in labels
            if any(
                token in _normalize_octane_label(label)
                for token in _DIAGNOSTIC_TOKENS
            )
        ]
        if not candidates:
            candidates = labels[:40]
        message = (
            "Could not resolve Octane parameter %r by description name. "
            "Matching labels: %s"
        )
        if name in ("save_beauty", "denoised_beauty"):
            log.warning(message, name, ", ".join(candidates) or "<none>")
        else:
            log.debug(message, name, ", ".join(candidates) or "<none>")
        return None

    log.debug(
        "Resolved Octane parameter %r to %r (ID %s)",
        name,
        best_label,
        best_id,
    )
    return best_id


def _iter_octane_param_ids(video_post, name):
    """Yield candidate parameter IDs, preferred resolution first."""
    discover_first = name in _DISCOVERY_FIRST
    if discover_first:
        param_id = find_octane_param_id(video_post, name)
        if param_id is not None:
            yield param_id

    for symbol in _OCTANE_PARAM_NAMES.get(name, ()):
        param_id = getattr(c4d, symbol, None)
        if param_id is not None:
            yield param_id

    if not discover_first:
        param_id = find_octane_param_id(video_post, name)
        if param_id is not None:
            yield param_id


def get_octane_param_value(video_post, name):
    """Return whether an Octane parameter exists and its current value.

    Arguments:
        video_post (c4d.documents.BaseVideoPost): Octane video post.
        name (str): Logical parameter name from `_OCTANE_PARAM_NAMES`.

    Returns:
        tuple[bool, Any]: `(found, value)` where `found` is False when the
            parameter is unavailable.

    """
    for param_id in _iter_octane_param_ids(video_post, name):
        try:
            return True, video_post[param_id]
        except (AttributeError, KeyError, TypeError, RuntimeError):
            continue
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
    for param_id in _iter_octane_param_ids(video_post, name):
        try:
            video_post[param_id] = value
            return True
        except (AttributeError, KeyError, TypeError, RuntimeError):
            continue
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


def get_octane_frame_separator(video_post):
    """Return the configured separator between name, pass and frame number.

    Arguments:
        video_post (c4d.documents.BaseVideoPost): Octane video post.

    Returns:
        str: The configured separator, which may be an empty string. Falls
            back to "_" only when the parameter is unavailable or not a
            string.

    """
    found, value = get_octane_param_value(video_post, "separator")
    if found and isinstance(value, str):
        return value
    return DEFAULT_OCTANE_FRAME_SEPARATOR


def get_octane_format_extension(format_name):
    """Return the file extension for an Octane format display label.

    Arguments:
        format_name (Optional[str]): Octane file format display label.

    Returns:
        Optional[str]: Extension including the dot, or None when the label is
            unrecognized.

    """
    if not format_name:
        return None

    normalized = str(format_name).upper()
    for token, extension in _FORMAT_EXTENSIONS.items():
        if token in normalized:
            return extension
    return None


def build_octane_filepath(
    base_path,
    pass_name,
    frame,
    extension,
    separator=DEFAULT_OCTANE_FRAME_SEPARATOR,
):
    """Build an Octane output filepath for a single frame.

    Octane appends the pass name and then the frame number to the Render Pass
    File path, e.g. ``//scene/renders/scene_DeMain_0001.png``.

    Arguments:
        base_path (str): Resolved Render Pass File path.
        pass_name (str): Pass suffix like "Main" or "DeMain". Use an empty
            string when the renderer writes a multilayer file without a pass
            suffix.
        frame (int): Frame number.
        extension (str): File extension including the dot.
        separator (str): Separator between name, pass and frame number.

    Returns:
        str: The resolved output filepath.

    """
    head = base_path
    if extension and head.lower().endswith(extension.lower()):
        head = head[: -len(extension)]

    suffix = f"{separator}{pass_name}" if pass_name else ""
    frame_str = str(frame).zfill(OCTANE_FRAME_PADDING)
    return f"{head}{suffix}{separator}{frame_str}{extension}"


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
