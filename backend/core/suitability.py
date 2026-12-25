def unsuitable_reason(user, dish):
    unsafe = set(user["allergens"]) & set(dish["allergens"])
    if unsafe:
        return f"Dish contains your allergens {', '.join(sorted(unsafe))}"
    allowed = {
        "veg": dish["veg_type"] == "veg",
        "jain": dish["jain_friendly"],
        "eggetarian": dish["veg_type"] in ("veg", "egg"),
        "nonveg": True
    }

    if not allowed[user["diet"]]:
        return f"Dish does not match your {user['diet']} diet"
    return None
