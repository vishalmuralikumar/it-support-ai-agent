"""Cold backup of the Compose agent volume; restore only to a new volume."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile


def docker(*args, **kwargs):
    return subprocess.run(["docker", *args], check=True, **kwargs)


def output(*args):
    return docker(*args, capture_output=True, text=True).stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["backup", "restore"])
    parser.add_argument("archive", type=Path)
    parser.add_argument("--volume", help="New restore volume name")
    args = parser.parse_args()
    archive = args.archive.resolve()
    cid = output("compose", "ps", "-aq", "agent")
    if not cid:
        parser.error("Create the Compose agent container first")
    image = output("inspect", "-f", "{{.Image}}", cid)
    volume = output("inspect", "-f", '{{range .Mounts}}{{if eq .Destination "/app/data"}}{{.Name}}{{end}}{{end}}', cid)
    if not volume:
        parser.error("Agent requires a named data volume")
    if args.action == "backup":
        if archive.exists():
            parser.error("Choose a new backup filename")
        archive.parent.mkdir(parents=True, exist_ok=True)
        running = output("inspect", "-f", "{{.State.Running}}", cid) == "true"
        with tempfile.TemporaryDirectory(dir=archive.parent) as temp:
            staged = Path(temp) / "backup.tar.gz"
            if running:
                docker("compose", "stop", "-t", "190", "agent")
            try:
                with staged.open("wb") as stream:
                    docker("run", "--rm", "--network", "none", "-v", volume+":/snapshot:ro",
                           image, "tar", "-czf", "-", "-C", "/snapshot", ".", stdout=stream)
                os.link(staged, archive)
            finally:
                if running:
                    docker("compose", "start", "agent")
        print("Created", archive)
    else:
        if not args.volume or args.volume in output("volume", "ls", "-q").splitlines():
            parser.error("Restore requires a new volume name")
        with archive.open("rb") as stream:
            docker("volume", "create", args.volume)
            # Restore trusted backups only. Never mount or replace the live volume.
            docker("run", "-i", "--rm", "--network", "none", "-v", args.volume+":/app/data",
                   image, "tar", "-xzf", "-", "--no-same-owner", "-C", "/app/data", stdin=stream)
        print("Restored into", args.volume)


if __name__ == "__main__":
    main()
