"""Translations: one file per language, each with STRINGS = {English wording: translation}."""


def catalog(code):
    if code == "nl":
        from toolbox_app.locales import nl as m
    elif code == "de":
        from toolbox_app.locales import de as m
    elif code == "zh":
        from toolbox_app.locales import zh as m
    elif code == "ja":
        from toolbox_app.locales import ja as m
    elif code == "fr":
        from toolbox_app.locales import fr as m
    elif code == "sv":
        from toolbox_app.locales import sv as m
    elif code == "da":
        from toolbox_app.locales import da as m
    elif code == "it":
        from toolbox_app.locales import it as m
    elif code == "ru":
        from toolbox_app.locales import ru as m
    elif code == "ar":
        from toolbox_app.locales import ar as m
    else:
        return {}
    return m.STRINGS
