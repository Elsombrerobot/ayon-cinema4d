import logging

from ayon_core.pipeline.context_tools import get_current_task_entity
from ayon_core.pipeline.colorspace import (
    get_current_context_imageio_config_preset,
)
from ayon_core.settings import get_current_project_settings
from . import lib_octane
from .lib import (
    ensure_absolute_render_path,
    get_default_render_path,
    set_resolution_from_entity,
    set_frame_range_from_entity
)
from .lib_renderproducts import (
    find_video_post,
    REDSHIFT_RENDER_ENGINE_ID,
    set_scene_ocio_config
)
import c4d

log = logging.getLogger(__name__)

OCTANE_RENDER_PATH = "renders/cinema4d/$prj/$prj_"

RENDER_ENGINE_IDS = {
    "redshift": REDSHIFT_RENDER_ENGINE_ID,
    "octane": lib_octane.OCTANE_RENDER_ENGINE_ID,
}


def reset_frame_range():
    task_entity = get_current_task_entity()
    set_frame_range_from_entity(task_entity)


def reset_resolution():
    task_entity = get_current_task_entity()
    set_resolution_from_entity(task_entity)


def reset_colorspace():
    project_settings = get_current_project_settings()
    ocio_config = get_current_context_imageio_config_preset(
        project_settings=project_settings
    )
    if not ocio_config:
        log.info("No ocio config set.")
        return

    # Set the document colorspace to use OCIO from the OCIO env var
    doc = c4d.documents.GetActiveDocument()
    doc[c4d.DOCUMENT_COLOR_MANAGEMENT] = c4d.DOCUMENT_COLOR_MANAGEMENT_OCIO
    doc[c4d.DOCUMENT_OCIO_CONFIG] = "$OCIO"

    # Set preferred OCIO settings from project settings
    workfile = project_settings["cinema4d"]["imageio"]["workfile"]
    if workfile["enabled"]:

        set_scene_ocio_config(
            doc,
            config="$OCIO",
            display=workfile["display"],
            view=workfile["view"],
            colorspace=workfile["render"],
            thumbnails=workfile["thumbnails"],
        )

        render_data = doc.GetActiveRenderData()
        rs_video_post = find_video_post(render_data, REDSHIFT_RENDER_ENGINE_ID)
        if rs_video_post is not None:
            _set_redshift_colorspace(
                rs_video_post,
                render=workfile["render"],
                display=workfile["display"],
                view=workfile["view"],
            )

    c4d.EventAdd()


def reset_render_settings():
    doc = c4d.documents.GetActiveDocument()
    render_data = doc.GetActiveRenderData()

    render_engine = _get_default_render_engine()
    log.debug("Resetting render settings for engine: %s", render_engine)

    if render_engine == "octane":
        _reset_octane_render_settings(doc, render_data)
    else:
        _reset_standard_render_settings(doc, render_data, render_engine)

    c4d.EventAdd()


def _get_default_render_engine():
    """Return the configured default render engine key."""
    settings = get_current_project_settings()
    render_settings = (
        settings.get("cinema4d", {}).get("render_settings", {})
    )
    return render_settings.get("default_render_engine") or "redshift"


def _reset_standard_render_settings(doc, render_data, render_engine):
    """Reset render settings for Redshift or another C4D render engine."""
    if render_engine != "other":
        engine_id = RENDER_ENGINE_IDS.get(render_engine)
        if engine_id is None:
            log.warning(
                "Unknown default render engine %r; keeping the current "
                "renderer.",
                render_engine,
            )
        else:
            render_data[c4d.RDATA_RENDERENGINE] = engine_id

    # Make the regular image the default output. The multipass path and
    # settings remain configured but are not saved by default.
    render_data[c4d.RDATA_GLOBALSAVE] = True
    render_data[c4d.RDATA_SAVEIMAGE] = True
    render_data[c4d.RDATA_MULTIPASS_SAVEIMAGE] = False
    render_data[c4d.RDATA_FORMAT] = c4d.FILTER_EXR
    render_data[c4d.RDATA_MULTIPASS_ENABLE] = True
    render_data[c4d.RDATA_MULTIPASS_SUFFIX] = True
    render_data[c4d.RDATA_MULTIPASS_USERNAMES] = False
    render_data[c4d.RDATA_MULTIPASS_SAVEFORMAT] = c4d.FILTER_EXR

    try:
        render_path = get_default_render_path(doc)
    except ValueError as exc:
        log.warning("Cannot set render output paths: %s", exc)
        return

    render_data[c4d.RDATA_PATH] = render_path
    render_data[c4d.RDATA_MULTIPASS_FILENAME] = render_path
    log.debug("Set render output path to: %s", render_path)


def _reset_octane_render_settings(doc, render_data):
    """Reset render settings for Octane's own save path."""
    video_post = lib_octane.ensure_octane_video_post(render_data)
    if video_post is None:
        log.warning(
            "Octane is configured as the default render engine, but its "
            "video post could not be initialized. Keeping the current "
            "renderer."
        )
        return

    render_data[c4d.RDATA_RENDERENGINE] = lib_octane.OCTANE_RENDER_ENGINE_ID

    try:
        render_path = ensure_absolute_render_path(doc, OCTANE_RENDER_PATH)
    except ValueError as exc:
        render_path = None
        log.warning("Cannot set Octane render output path: %s", exc)

    # Octane saves the output itself, so the global Cinema 4D Save toggle
    # must stay off. Follow Cinema 4D's dependency order: enable the global
    # Save, configure the per-output Regular Image row and path, then disable
    # the global Save again. The row stays enabled because Cinema 4D's
    # command-line renderer requires an output image to start, even when a
    # third-party renderer writes the files.
    render_data[c4d.RDATA_GLOBALSAVE] = True
    if render_path:
        render_data[c4d.RDATA_PATH] = render_path
        render_data[c4d.RDATA_FORMAT] = c4d.FILTER_PNG
    render_data[c4d.RDATA_SAVEIMAGE] = True
    render_data[c4d.RDATA_MULTIPASS_SAVEIMAGE] = False
    render_data[c4d.RDATA_MULTIPASS_ENABLE] = True
    render_data[c4d.RDATA_GLOBALSAVE] = False
    log.debug(
        "Cinema 4D Save state: global=%s regular=%s path=%s",
        render_data[c4d.RDATA_GLOBALSAVE],
        render_data[c4d.RDATA_SAVEIMAGE],
        render_data[c4d.RDATA_PATH],
    )

    if not lib_octane.set_octane_param_value(video_post, "enabled", True):
        log.warning("Could not enable Octane Render AOV Group > Enable.")

    if not lib_octane.set_octane_param_value(
        video_post, "save_beauty", False
    ):
        log.warning("Could not disable Octane Render AOV Group > Save Beauty.")
    else:
        found, save_beauty = lib_octane.get_octane_param_value(
            video_post, "save_beauty"
        )
        if not found:
            log.warning(
                "Could not verify Octane Render AOV Group > Save Beauty "
                "after reset."
            )
        elif save_beauty:
            log.warning(
                "Octane Render AOV Group > Save Beauty is still enabled "
                "after reset."
            )

    if not lib_octane.set_octane_param_value(
        video_post, "denoised_beauty", True
    ):
        log.warning(
            "Could not enable Octane Render AOV Group > Denoised Beauty."
        )
    else:
        found, denoised_beauty = lib_octane.get_octane_param_value(
            video_post, "denoised_beauty"
        )
        if not found or not denoised_beauty:
            log.warning(
                "Octane Render AOV Group > Denoised Beauty is not enabled "
                "after reset."
            )

    # The Main tab's denoised beauty writes through the Cinema 4D Save path
    # and conflicts with Render Passes, which write through the Render AOV
    # Group path. Only one of them may be enabled.
    if not lib_octane.set_octane_param_value(
        video_post, "main_denoised_beauty", False
    ):
        log.warning(
            "Could not disable Octane Main > Use Denoised Beauty Pass. "
            "Disable it manually when Render AOV Group is enabled."
        )
    else:
        found, main_denoised = lib_octane.get_octane_param_value(
            video_post, "main_denoised_beauty"
        )
        if found and main_denoised:
            log.warning(
                "Octane Main > Use Denoised Beauty Pass is still enabled "
                "after reset."
            )

    if render_path is not None:
        if not lib_octane.set_octane_param_value(
            video_post, "savepath", render_path
        ):
            log.warning(
                "Could not set Octane Render AOV Group > Render Pass File."
            )
        else:
            log.debug("Set Octane render path to: %s", render_path)

    png_value = lib_octane.get_octane_format_value(video_post, "PNG")
    if png_value is None:
        log.warning(
            "Could not resolve the Octane PNG file format. Set Octane "
            "Render AOV Group > Format to PNG manually."
        )
    elif not lib_octane.set_octane_param_value(
        video_post, "fileformat", png_value
    ):
        log.warning("Could not set Octane Render AOV Group > Format to PNG.")

    # The render path now ends with "_", so keep the separator empty. This
    # makes Octane write "<name>_0001.exr" for both flat and multilayer output.
    if not lib_octane.set_octane_param_value(video_post, "separator", ""):
        log.warning("Could not clear Octane Render AOV Group > Separator.")
    else:
        found, separator = lib_octane.get_octane_param_value(
            video_post, "separator"
        )
        if not found or separator:
            log.warning(
                "Octane Render AOV Group > Separator is not empty after "
                "reset."
            )

    if not lib_octane.set_octane_param_value(video_post, "folders", False):
        log.warning("Could not disable Octane Render AOV Group > Folders.")

    # PNG does not support multilayer output; keep the option disabled when
    # the Octane version exposes it.
    lib_octane.set_octane_param_value(video_post, "multilayer", False)


def _set_redshift_colorspace(video_post, render, display, view):
    # TODO: video_post[REDSHIFT_RENDERER_COLOR_MANAGEMENT_OCIO_CONFIG]?
    # TODO: video_post[REDSHIFT_RENDERER_COLOR_MANAGEMENT_OCIO_USE_FILE_RULES]?
    video_post[c4d.REDSHIFT_RENDERER_COLOR_MANAGEMENT_OCIO_RENDERING_COLORSPACE] = render  # noqa: E501
    video_post[c4d.REDSHIFT_RENDERER_COLOR_MANAGEMENT_OCIO_DISPLAY] = display
    video_post[c4d.REDSHIFT_RENDERER_COLOR_MANAGEMENT_OCIO_VIEW] = view

