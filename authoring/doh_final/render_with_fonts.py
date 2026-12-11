"""Run the bundled renderer with fonts confined to its temporary user profile."""
import importlib.util
import shutil
from pathlib import Path

renderer_path = Path("/Users/ever727/.codex/plugins/cache/openai-primary-runtime/documents/26.1123.11515/skills/documents/render_docx.py")
spec = importlib.util.spec_from_file_location("bundled_docx_renderer", renderer_path)
renderer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(renderer)
original = renderer.convert_to_pdf


def convert_with_fonts(input_path, user_profile, *args, **kwargs):
    font_dir = Path(user_profile) / "user/fonts"
    font_dir.mkdir(parents=True, exist_ok=True)
    system_fonts = Path("/System/Library/Fonts/Supplemental")
    for name in ["Songti.ttc", "Times New Roman.ttf", "Times New Roman Bold.ttf",
                 "Times New Roman Italic.ttf", "Times New Roman Bold Italic.ttf"]:
        shutil.copyfile(system_fonts / name, font_dir / name)
    return original(input_path, user_profile, *args, **kwargs)


renderer.convert_to_pdf = convert_with_fonts
renderer.main()
