"""Create a project folder from the skill's template.

  python scripts/new_project.py DESTINATION [--blender PATH]

Copies the template and creates the empty working folders. The destination must
not exist or must be empty. This script never overwrites project files.
"""
import argparse
import os
import shutil


SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("destination", help="new project folder")
    parser.add_argument("--blender", metavar="PATH", help="Blender executable to pin for this project")
    args = parser.parse_args()

    dest = os.path.abspath(os.path.expanduser(args.destination))
    if os.path.exists(dest) and os.listdir(dest):
        raise SystemExit(f"{dest} exists and is not empty")

    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copytree(
        os.path.join(SKILL, "template"),
        dest,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    for folder in (
        "concepts", "views", "refs", "briefs", "previews", "renders", "review",
        "review/keys", "logs", "out",
    ):
        os.makedirs(os.path.join(dest, folder), exist_ok=True)

    if args.blender:
        blender_path = os.path.abspath(os.path.expanduser(args.blender))
        with open(os.path.join(dest, "blender_path.txt"), "w", encoding="utf-8") as fh:
            fh.write(blender_path + "\n")

    print("project ready:", dest)
    print("next: write parts.json, then run: python tools/envelope_check.py")


if __name__ == "__main__":
    main()
