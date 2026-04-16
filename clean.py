#!/usr/bin/env python3

from pathlib import Path
import shutil

TARGET_FILES = {"results.xml", "dump.vcd"}
TARGET_DIRS = {"sim_build", "__pycache__"}


def scan_directory(base_path: Path):
    found_files = []
    found_dirs = []

    for path in base_path.rglob("*"):
        if path.is_file() and path.name in TARGET_FILES:
            found_files.append(path)

        elif path.is_dir() and path.name in TARGET_DIRS:
            found_dirs.append(path)

    return found_files, found_dirs


def delete_items(files, dirs):
    # Delete files
    for f in files:
        try:
            f.unlink()
            print(f"Deleted file: {f}")
        except Exception as e:
            print(f"Failed to delete file {f}: {e}")

    # Delete directories
    for d in dirs:
        try:
            shutil.rmtree(d)
            print(f"Deleted directory: {d}")
        except Exception as e:
            print(f"Failed to delete directory {d}: {e}")


def main():
    base_dir = Path(__file__).resolve().parent
    print(f"Scanning directory: {base_dir}\n")

    files, dirs = scan_directory(base_dir)

    print("=== Files to delete ===")
    for f in files:
        print(f)

    print("\n=== Directories to delete ===")
    for d in dirs:
        print(d)

    if not files and not dirs:
        print("\nNothing to delete.")
        return

    # Safety confirmation
    confirm = input("\nProceed with deletion? (y/N): ").strip().lower()
    if confirm == "y":
        delete_items(files, dirs)
        print("\nDone.")
    else:
        print("\nAborted.")


if __name__ == "__main__":
    main()