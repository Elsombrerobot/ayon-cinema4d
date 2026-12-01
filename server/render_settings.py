from ayon_server.settings import BaseSettingsModel, SettingsField


def render_engines_enum():
    """Available render engines for reset render settings."""
    return [
        {"value": "redshift", "label": "Redshift"},
        {"value": "octane", "label": "Octane"},
        {
            "value": "other",
            "label": "Other (keep the current renderer)",
        },
    ]


class RenderSettingsModel(BaseSettingsModel):
    default_render_engine: str = SettingsField(
        "redshift",
        title="Default render engine",
        description=(
            "Renderer selected by the Reset Render Settings menu command."
        ),
        enum_resolver=render_engines_enum,
    )


DEFAULT_RENDER_SETTINGS = {
    "default_render_engine": "redshift",
}
