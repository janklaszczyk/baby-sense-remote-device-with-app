'''file used to deploy the baby-sense project to the XIAO device via mpremote.'''

from pathlib import Path
import subprocess
import sys


# =========================
# Configuration
# =========================

PORT = "COM8"

# Files/directories to deploy
DEPLOY_ITEMS = [
    "main.py",
    "app",
    "lib",
    "saturation.py",
    "algorithm.py"
]

# Directories/files to ignore
IGNORE_DIRS = {
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    "mypy_cache",
}

IGNORE_FILES = {
    "deploy.py",
    "README.md",
}


# =========================
# Helpers
# =========================

PROJECT_ROOT = Path(__file__).resolve().parent / "remote_device" # change this path accordingly


def run_mpremote(*args):
    """Run mpremote and stop on error."""
    command = ["mpremote", "connect", PORT, *args]

    print("\n$", " ".join(str(x) for x in command))

    result = subprocess.run(command)

    if result.returncode != 0:
        print("\nERROR: mpremote command failed.")
        sys.exit(result.returncode)


def remote_mkdir(path):
    command = ["mpremote", "connect", PORT, "fs", "mkdir", f":{path}"]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True
    )

    if result.returncode != 0:
        if "File exists" in result.stderr or "File exists" in result.stdout:
            return

        print(result.stderr)
        print(f"\nERROR: Could not create directory: {path}")
        sys.exit(result.returncode)


def upload_file(local_path, remote_path):
    """Upload one file to XIAO."""
    run_mpremote(
        "fs",
        "cp",
        str(local_path),
        f":{remote_path}",
    )


# =========================
# Main deployment
# =========================

def main():
    selected_items = sys.argv[1:] or DEPLOY_ITEMS

    print("=" * 50)
    print("Deploying baby-sense to XIAO")
    print("=" * 50)
    print(f"Project: {PROJECT_ROOT}")
    print(f"Device:  {PORT}")

    paths = []
    allowed_roots = {Path(item).parts[0] for item in DEPLOY_ITEMS}
    for item in selected_items:
        path = (PROJECT_ROOT / item).resolve()
        try:
            relative = path.relative_to(PROJECT_ROOT)
        except ValueError:
            print(f"\nERROR: Path is outside the project: {item}")
            sys.exit(1)

        if not path.exists():
            print(f"\nERROR: {path} does not exist.")
            sys.exit(1)

        if not relative.parts or relative.parts[0] not in allowed_roots:
            print(f"\nERROR: Path is not included in the deployment set: {item}")
            sys.exit(1)

        paths.append((relative.as_posix(), path))

    # Deploy each item
    for item, local_path in paths:

        # Single file
        if local_path.is_file():
            print(f"\nUploading {item}...")
            remote_parent = Path(item).parent.as_posix()
            if remote_parent != ".":
                remote_path = ""
                for part in Path(item).parent.parts:
                    remote_path = (
                        part if not remote_path else remote_path + "/" + part
                    )
                    remote_mkdir(remote_path)
            upload_file(local_path, item)
            continue

        # Directory
        print(f"\nProcessing directory: {item}/")

        # Create root directory
        remote_path = ""
        for part in Path(item).parts:
            remote_path = part if not remote_path else remote_path + "/" + part
            remote_mkdir(remote_path)

        # Walk recursively
        for path in local_path.rglob("*"):

            # Skip ignored directories
            if any(part in IGNORE_DIRS for part in path.parts):
                continue

            if path.is_dir():
                relative = path.relative_to(PROJECT_ROOT)
                remote_mkdir(relative.as_posix())

            elif path.is_file():

                if path.name in IGNORE_FILES:
                    continue

                relative = path.relative_to(PROJECT_ROOT)
                remote_path = relative.as_posix()

                print(f"  Uploading: {remote_path}")
                upload_file(path, remote_path)

    print("\n" + "=" * 50)
    print("Deployment complete.")
    print("=" * 50)


if __name__ == "__main__":
    main()