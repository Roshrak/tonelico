#!/usr/bin/env python3
import os
import re
import subprocess
import time
from pathlib import Path

os.environ["PATH"] = (
    "/run/wrappers/bin:/run/current-system/sw/bin:/etc/profiles/per-user/aesc/bin:"
    "/home/aesc/.nix-profile/bin:/home/aesc/.local/bin:" + os.environ.get("PATH", "")
)


def send_tg(msg: str) -> None:
    try:
        subprocess.run(
            ["/home/aesc/.local/bin/telegram_send.py", msg],
            timeout=20,
            check=False,
        )
    except Exception:
        pass


def get_ram_free() -> str:
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                kb = int(line.split()[1])
                return f"{kb / (1024 * 1024):.1f} GiB"
    except Exception:
        pass
    return "unknown"


def active_gen_info() -> tuple[str, str, str]:
    current_link = subprocess.check_output(
        ["readlink", "/nix/var/nix/profiles/system"], text=True
    ).strip()
    m = re.fullmatch(r"system-(\d+)-link", current_link)
    if not m:
        return current_link, "unknown", "previous"
    num = int(m.group(1))
    return current_link, str(num), f"system-{max(1, num - 1)}-link"


def main() -> int:
    start_ts = time.time()
    log_path = Path("/home/aesc/.hermes/cache/scratch/safe-update.log")
    roots_dir = Path("/home/aesc/.local/share/nix-roots")
    out_link = roots_dir / "pending-system-build"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    roots_dir.mkdir(parents=True, exist_ok=True)

    drv = subprocess.check_output(
        [
            "nix",
            "eval",
            "--no-write-lock-file",
            "--raw",
            "path:/etc/nixos#nixosConfigurations.tonelico.config.system.build.toplevel.drvPath",
        ],
        text=True,
    ).strip()
    subprocess.run(
        ["ln", "-sfn", drv, str(roots_dir / "pending-system-drv")],
        check=False,
    )

    with log_path.open("w") as logf:
        proc = subprocess.Popen(
            [
                "nixos-rebuild",
                "build",
                "--no-write-lock-file",
                "--max-jobs",
                "2",
                "--cores",
                "4",
                "--flake",
                "path:/etc/nixos#tonelico",
            ],
            cwd=str(roots_dir),
            stdout=logf,
            stderr=subprocess.STDOUT,
            text=True,
        )

        last_update = time.time()
        while proc.poll() is None:
            time.sleep(10)
            now = time.time()
            if now - last_update >= 600:
                last_update = now
                mins = int((now - start_ts) // 60)
                tail_line = "downloading/building..."
                try:
                    lines = [
                        line.strip()
                        for line in log_path.read_text(errors="ignore").splitlines()
                        if line.strip()
                    ]
                    if lines:
                        tail_line = lines[-1][:120]
                except Exception:
                    pass
                send_tg(
                    f"⏳ **NixOS Update Progress ({mins}m elapsed)**\n"
                    f"- **Step**: `{tail_line}`\n"
                    f"- **RAM Available**: `{get_ram_free()}`"
                )

        rc = proc.returncode

    if rc != 0:
        send_tg(f"⚠️ **NixOS Build exited with code {rc}**. Check `{log_path}`.")
        return rc

    res_link = roots_dir / "result"
    built_system = str(res_link.resolve())
    subprocess.run(["ln", "-sfn", built_system, str(out_link)], check=False)

    subprocess.run(
        [
            "/run/wrappers/bin/sudo",
            "nixos-rebuild",
            "--no-reexec",
            "dry-activate",
            "--store-path",
            built_system,
        ],
        check=True,
    )
    subprocess.run(
        [
            "/run/wrappers/bin/sudo",
            "nixos-rebuild",
            "--no-reexec",
            "switch",
            "--store-path",
            built_system,
        ],
        check=True,
    )

    current_gen, gen_num, prev_gen = active_gen_info()

    if Path("/etc/nixos/.git").exists():
        subprocess.run(["git", "-C", "/etc/nixos", "add", "-A"], check=False)
        subprocess.run(
            [
                "git",
                "-C",
                "/etc/nixos",
                "commit",
                "-m",
                f"NixOS update (Gen {gen_num})",
            ],
            check=False,
        )
    subprocess.run(["/home/aesc/tonelico/export.sh"], check=True)
    subprocess.run(["git", "-C", "/home/aesc/tonelico", "add", "-A"], check=False)
    subprocess.run(
        [
            "git",
            "-C",
            "/home/aesc/tonelico",
            "commit",
            "-m",
            f"Sync post-switch NixOS Generation {gen_num} state",
        ],
        check=False,
    )
    subprocess.run(
        ["git", "-C", "/home/aesc/tonelico", "push", "origin", "main"],
        check=False,
    )
    subprocess.run(["/home/aesc/.local/bin/hermes-memory-guard"], check=False)

    mins = int((time.time() - start_ts) // 60)
    send_tg(
        f"✅ **NixOS Update Complete ({mins}m total)**\n"
        f"- **Active Generation**: `{current_gen}` (`{built_system}`)\n"
        f"- **Fallback Preserved**: `{prev_gen}`\n"
        f"- **GitHub (`Roshrak/tonelico`)**: Synced & pushed"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
