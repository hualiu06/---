from pixel_pet.preferences import JsonPreferences, default_preferences_path


def test_json_preferences_round_trip_and_corrupt_file_fallback(tmp_path) -> None:
    path = tmp_path / "preferences.json"
    preferences = JsonPreferences(path)

    assert preferences.get_float("pet_display_scale", 2.0) == 2.0
    preferences.set_float("pet_display_scale", 2.5)
    preferences.set_string("pet_name", "赤兔")
    assert JsonPreferences(path).get_float("pet_display_scale", 2.0) == 2.5
    assert JsonPreferences(path).get_string("pet_name", "小红马") == "赤兔"

    path.write_text("not json", encoding="utf-8")
    assert preferences.get_float("pet_display_scale", 1.25) == 1.25
    preferences.set_float("pet_display_scale", 3.0)
    assert preferences.get_float("pet_display_scale", 1.25) == 3.0
    assert preferences.get_string("pet_name", "小红马") == "小红马"


def test_preferences_ignore_non_finite_values_and_expose_default_path(tmp_path) -> None:
    preferences = JsonPreferences(tmp_path / "preferences.json")
    preferences.set_float("pet_display_scale", float("nan"))
    assert preferences.get_float("pet_display_scale", 1.25) == 1.25
    assert default_preferences_path(tmp_path) == tmp_path / "preferences.json"
