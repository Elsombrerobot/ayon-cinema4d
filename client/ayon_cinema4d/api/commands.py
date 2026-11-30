import logging

from ayon_core.pipeline.context_tools import get_current_task_entity
from ayon_core.pipeline.colorspace import (
    get_current_context_imageio_config_preset,
)
from ayon_core.settings import get_current_project_settings
from .lib import (
    ensure_render_output_enabled,
    get_default_render_path,
    iter_enabled_render_outputs,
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

    # TODO: Add redshift data if not existing
    #       Set as active renderer

    # Set the renderer to Redshift
    render_data[c4d.RDATA_RENDERENGINE] = REDSHIFT_RENDER_ENGINE_ID

    # Keep the artist's output selection. If neither regular image nor
    # multipass is enabled, default to multipass so the scene still renders.
    ensure_render_output_enabled(render_data)

    # Set absolute tokenized output paths. The tokens are resolved at render
    # time, but making the root absolute keeps renders next to the workfile
    # instead of next to the published workfile that renders on the farm.
    try:
        render_path = get_default_render_path(doc)
    except ValueError as exc:
        log.warning("Cannot set render output paths: %s", exc)
    else:
        for path_key, _label in iter_enabled_render_outputs(render_data):
            render_data[path_key] = render_path
        log.debug("Set render output path to: %s", render_path)

    if render_data[c4d.RDATA_MULTIPASS_SAVEIMAGE]:
        render_data[c4d.RDATA_MULTIPASS_ENABLE] = True  # enable multi-layer
        render_data[c4d.RDATA_MULTIPASS_SUFFIX] = True  # pass name suffix
        # Use the names of the multipass in render settings.
        render_data[c4d.RDATA_MULTIPASS_USERNAMES] = False
        # Set EXR file format.
        render_data[c4d.RDATA_MULTIPASS_SAVEFORMAT] = c4d.FILTER_EXR

    # Trigger update
    c4d.EventAdd()


def _set_redshift_colorspace(video_post, render, display, view):
    # TODO: video_post[REDSHIFT_RENDERER_COLOR_MANAGEMENT_OCIO_CONFIG]?
    # TODO: video_post[REDSHIFT_RENDERER_COLOR_MANAGEMENT_OCIO_USE_FILE_RULES]?
    video_post[c4d.REDSHIFT_RENDERER_COLOR_MANAGEMENT_OCIO_RENDERING_COLORSPACE] = render  # noqa: E501
    video_post[c4d.REDSHIFT_RENDERER_COLOR_MANAGEMENT_OCIO_DISPLAY] = display
    video_post[c4d.REDSHIFT_RENDERER_COLOR_MANAGEMENT_OCIO_VIEW] = view

