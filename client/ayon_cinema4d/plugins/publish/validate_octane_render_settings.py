"""Validate Octane render settings before publishing."""

import os

import pyblish.api
import c4d

from ayon_core.pipeline.publish import PublishValidationError

from ayon_cinema4d.api import lib_octane


class ValidateOctaneRenderSettings(pyblish.api.InstancePlugin):
    """Validate Octane-specific render output settings.

    Octane writes its own files. The global Cinema 4D Save toggle must stay
    disabled, but the Regular Image output stays enabled with a path so the
    command-line renderer has an output image. The Octane Render AOV Group must
    be enabled with an absolute output path, and the passes must be written as
    one sequence.
    """

    label = "Validate Octane Render Settings"
    order = pyblish.api.ValidatorOrder
    families = ["render"]
    hosts = ["cinema4d"]
    optional = False

    settings_category = "cinema4d"

    def process(self, instance):
        doc = instance.context.data["doc"]
        take_data = doc.GetTakeData()
        take = instance.data["transientData"]["take"]
        render_data, _base_take = take.GetEffectiveRenderData(take_data)

        if (
            render_data[c4d.RDATA_RENDERENGINE]
            != lib_octane.OCTANE_RENDER_ENGINE_ID
        ):
            return

        video_post = lib_octane.get_octane_video_post(render_data)
        if video_post is None:
            raise PublishValidationError(
                "Octane video post is missing.",
                title="Octane renderer not initialized",
                description=(
                    "Octane is selected as the renderer, but no Octane "
                    "video post exists in the render settings.\n\n"
                    "Reselect Octane Renderer in the Render Settings "
                    "renderer dropdown so Octane initializes its settings, "
                    "then try again."
                ),
            )

        errors = []
        self._validate_octane_save_settings(video_post, errors)
        self._validate_c4d_save_settings(render_data, errors)

        if errors:
            raise PublishValidationError(
                "Octane render settings are invalid. See the log for "
                "details.",
                title="Invalid Octane settings",
                description=(
                    "Octane writes the render output itself, so its output "
                    "settings and the Cinema 4D save settings must not "
                    "overlap.\n\n"
                    "Fix the following:\n\n"
                    + "\n".join(f"- {error}" for error in errors)
                ),
            )

    def _validate_octane_save_settings(self, video_post, errors):
        found, enabled = lib_octane.get_octane_param_value(
            video_post, "enabled"
        )
        if not found:
            self._add_error(
                errors,
                "Could not read Octane Render AOV Group > Enable. "
                "Check that Octane is correctly initialized.",
            )
        elif not enabled:
            self._add_error(
                errors,
                "Enable Octane Render AOV Group > Enable so Octane writes "
                "the render output.",
            )

        found_main_denoised, main_denoised = (
            lib_octane.get_octane_param_value(
                video_post, "main_denoised_beauty"
            )
        )
        if found and enabled and found_main_denoised and main_denoised:
            self._add_error(
                errors,
                "Disable Octane Main > Use Denoised Beauty Pass when Render "
                "AOV Group > Enable is on. Both would write the output.",
            )

        found, savepath = lib_octane.get_octane_param_value(
            video_post, "savepath"
        )
        if not found:
            self._add_error(
                errors,
                "Could not read Octane Render AOV Group > Render Pass File. "
                "Check that Octane is correctly initialized.",
            )
        elif not savepath:
            self._add_error(
                errors,
                "Set Octane Render AOV Group > Render Pass File to an "
                "absolute tokenized path; it is currently empty.",
            )
        elif not os.path.isabs(savepath):
            self._add_error(
                errors,
                "Octane Render AOV Group > Render Pass File must be "
                f"absolute: {savepath}",
            )

        format_value, format_name = lib_octane.get_octane_file_format(
            video_post
        )
        supports_multilayer = lib_octane.format_supports_multilayer(
            format_name
        )
        if supports_multilayer is None:
            label = format_name or format_value or "<unknown>"
            self._add_error(
                errors,
                f"Could not determine whether Octane format '{label}' "
                "supports multilayer files. Enable Multilayer File for "
                "EXR/TIFF/PSD or disable Folders for JPG/PNG.",
            )
        elif supports_multilayer:
            found, multilayer = lib_octane.get_octane_param_value(
                video_post, "multilayer"
            )
            if not found:
                self._add_error(
                    errors,
                    "Could not read Octane Render AOV Group > Multilayer "
                    f"File. Enable it for '{format_name}' so all passes are "
                    "saved in one sequence.",
                )
            elif not multilayer:
                self._add_error(
                    errors,
                    "Enable Octane Render AOV Group > Multilayer File for "
                    f"'{format_name}' so all passes are saved in one "
                    "sequence.",
                )
        else:
            found, folders = lib_octane.get_octane_param_value(
                video_post, "folders"
            )
            if not found:
                self._add_error(
                    errors,
                    "Could not read Octane Render AOV Group > Folders. "
                    f"Disable it for '{format_name}' so passes are saved in "
                    "one sequence.",
                )
            elif folders:
                self._add_error(
                    errors,
                    "Disable Octane Render AOV Group > Folders for "
                    f"'{format_name}' so passes are saved in one sequence.",
                )
            self._validate_octane_beauty_output(video_post, errors)

    def _validate_octane_beauty_output(self, video_post, errors):
        found_save, save_beauty = lib_octane.get_octane_param_value(
            video_post, "save_beauty"
        )
        found_denoised, denoised_beauty = lib_octane.get_octane_param_value(
            video_post, "denoised_beauty"
        )

        if not found_save and not found_denoised:
            self._add_error(
                errors,
                "Could not read Octane Render AOV Group > Save Beauty or "
                "Denoised Beauty. Check that Octane is correctly "
                "initialized.",
            )
            return

        if (
            (found_save and save_beauty)
            or (found_denoised and denoised_beauty)
        ):
            return

        self._add_error(
            errors,
            "Enable Octane Render AOV Group > Save Beauty or Denoised "
            "Beauty so there is an image to publish.",
        )

    def _validate_c4d_save_settings(self, render_data, errors):
        if render_data[c4d.RDATA_GLOBALSAVE]:
            self._add_error(
                errors,
                "Disable Render Settings > Save (global save). Octane saves "
                "the output itself.",
            )
            if render_data[c4d.RDATA_SAVEIMAGE]:
                self._add_error(
                    errors,
                    "Disable Render Settings > Save > Regular Image > Save. "
                    "Octane saves the output itself.",
                )
            return

        if not render_data[c4d.RDATA_SAVEIMAGE]:
            self._add_error(
                errors,
                "Enable Render Settings > Save > Regular Image > Save (the "
                "checkbox next to the file path) while keeping the global "
                "Save disabled. Cinema 4D's command-line renderer requires an "
                "output image to start; Octane still writes the files.",
            )

        if not render_data[c4d.RDATA_PATH]:
            self._add_error(
                errors,
                "Set a path in Render Settings > Save > Regular Image so "
                "Cinema 4D's command-line renderer has an output image.",
            )

        if not render_data[c4d.RDATA_MULTIPASS_ENABLE]:
            self.log.warning(
                "Cinema 4D Multi-Pass rendering is disabled. Octane "
                "requires the Multi-Pass toggle to be enabled to save "
                "render passes."
            )

    def _add_error(self, errors, message):
        self.log.error(message)
        errors.append(message)
