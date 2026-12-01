from ayon_server.settings import BaseSettingsModel, SettingsField

from .imageio import DEFAULT_IMAGEIO_SETTINGS, Cinema4DImageIOModel
from .create import CreatePluginsModel
from .publish import DEFAULT_PUBLISH_SETTINGS, PublishPluginsModel
from .render_settings import (
    DEFAULT_RENDER_SETTINGS,
    RenderSettingsModel,
)

DEFAULT_VALUES = {
    "imageio": DEFAULT_IMAGEIO_SETTINGS,
    "render_settings": DEFAULT_RENDER_SETTINGS,
    "publish": DEFAULT_PUBLISH_SETTINGS,
}


class Cinema4DSettings(BaseSettingsModel):
    imageio: Cinema4DImageIOModel = SettingsField(
        default_factory=Cinema4DImageIOModel,
        title="Color Management (ImageIO)"
    )
    render_settings: RenderSettingsModel = SettingsField(
        default_factory=RenderSettingsModel,
        title="Render settings",
    )
    create: CreatePluginsModel = SettingsField(
        default_factory=CreatePluginsModel,
        title="Create plugins",
    )
    publish: PublishPluginsModel = SettingsField(
        default_factory=PublishPluginsModel,
        title="Publish plugins",
    )
