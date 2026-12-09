def add_flash(request, message: str, category: str = "success") -> None:
    messages = request.session.get("flash_messages", [])
    messages.append({"message": message, "category": category})
    request.session["flash_messages"] = messages