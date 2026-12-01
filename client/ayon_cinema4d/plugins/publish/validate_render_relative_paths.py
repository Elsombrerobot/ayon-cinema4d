import os
import inspect

import pyblish.api
import c4d

from ayon_core.pipeline.publish import (
    OptionalPyblishPluginMixin,
    PublishValidationError,
    RepairAction,
)

from ayon_cinema4d.api.lib import (
    DEFAULT_RENDER_PATH,
    ensure_absolute_render_path,
    ensure_render_output_enabled,
    iter_enabled_render_outputs,
)
from ayon_cinema4d.api.lib_octane import OCTANE_RENDER_ENGINE_ID


class ValidateRenderRelativePaths(
    pyblish.api.InstancePlugin, OptionalPyblishPluginMixin
):
    """Validates render scene does not use relative paths.

    Because the scene will be rendered from the published folder if it renders
    to a relative path then the output will end up in the publish folder
    instead of the expected location.

    """

    label = "Validate Render Relative Paths"
    order = pyblish.api.ValidatorOrder
    families = ["render"]
    optional = False
    actions = [RepairAction]

    settings_category = "cinema4d"

    def process(self, instance: pyblish.api.Instance):
        if not self.is_active(instance.data):
            return

        doc: c4d.documents.BaseDocument = instance.context.data["doc"]
        take_data = doc.GetTakeData()
        take: c4d.modules.takesystem.BaseTake = instance.data["transientData"][
            "take"
        ]
        render_data, _base_take = take.GetEffectiveRenderData(take_data)

        # Octane saves through its own Render AOV Group settings, so the
        # Cinema 4D save paths are intentionally disabled.
        if render_data[c4d.RDATA_RENDERENGINE] == OCTANE_RENDER_ENGINE_ID:
            return

        enabled_outputs = list(
            iter_enabled_render_outputs(render_data)
        )
        if not enabled_outputs:
            raise PublishValidationError(
                "No render output is enabled.",
                description=(
                    "Enable the regular image or multipass output in the "
                    "Cinema 4D render settings. The repair action enables "
                    "multipass."
                ),
            )

        invalid = False
        for path_key, label in enabled_outputs:
            token_path: str = render_data[path_key]
            if not os.path.isabs(token_path):
                self.log.error(
                    f"{label} render output path is relative or empty:\n"
                    f"{token_path}"
                )
                invalid = True

        if invalid:
            raise PublishValidationError(
                "Please use an absolute path for render output.",
                description=self.get_description(),
            )

    @classmethod
    def repair(cls, instance: pyblish.api.Instance):
        current_file = instance.context.data["currentFile"]
        if not current_file:
            raise RuntimeError(
                "Cannot repair relative paths because the current "
                "file path is unknown. Please save the Cinema 4D "
                "project and try again."
            )
        doc: c4d.documents.BaseDocument = instance.context.data["doc"]
        take_data = doc.GetTakeData()
        take: c4d.modules.takesystem.BaseTake = instance.data["transientData"][
            "take"
        ]
        render_data, _base_take = take.GetEffectiveRenderData(take_data)

        # If the artist disabled every output, enable multipass so there is a
        # path to repair.
        ensure_render_output_enabled(render_data)

        for path_key, label in iter_enabled_render_outputs(render_data):
            token_path: str = render_data[path_key]
            if not token_path:
                token_path = DEFAULT_RENDER_PATH

            try:
                render_data[path_key] = ensure_absolute_render_path(
                    doc, token_path
                )
            except ValueError as exc:
                raise RuntimeError(
                    f"Cannot repair {label}: {exc}"
                ) from exc

        c4d.EventAdd()

    @classmethod
    def get_description(cls) -> str:
        return inspect.cleandoc(
            """### Render paths are not absolute

            The enabled render output paths must be absolute and non-empty.

            Relative paths can lead to renders being saved in unexpected
            locations due to the render possibly occurring from a published
            workfile.

            Use the 'Repair' action to convert relative or empty paths to
            absolute paths based on the current Cinema4D project folder.
        """
        )
