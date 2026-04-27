def ui_preferences(request):
    theme = "dark"
    if request.user.is_authenticated and hasattr(request.user, "theme_preference"):
        theme = request.user.theme_preference
    return {"ui_theme": theme}
