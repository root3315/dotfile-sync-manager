#!/usr/bin/env python3
"""
Dotfile Sync Manager
Keep your dotfiles in sync across machines with version control and backups.
"""

import os
import sys
import json
import shutil
import hashlib
import logging
import argparse
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Tuple

# Default configuration
DEFAULT_CONFIG_FILE = ".dotfiles-config.json"
DEFAULT_DOTFILES_REPO = ".dotfiles-repo"
DEFAULT_BACKUP_DIR = ".dotfiles-backups"
KNOWN_DOTFILES = [
    ".bashrc", ".zshrc", ".vimrc", ".tmux.conf", ".gitconfig",
    ".gitignore_global", ".inputrc", ".profile", ".bash_profile",
    ".zshenv", ".zprofile", ".zlogin", ".zlogout", ".config/nvim/init.vim",
    ".config/nvim/init.lua", ".config/htop/htoprc", ".config/alacritty/alacritty.yml",
    ".config/alacritty/alacritty.toml", ".config/kitty/kitty.conf", ".Xresources",
    ".xinitrc", ".xsession", ".emacs", ".spacemacs", ".doom.d/init.el",
    ".config/fish/config.fish", ".ssh/config", ".local/share/applications/mimeapps.list",
    ".p10k.zsh", ".config/starship.toml", ".wgetrc", ".curlrc",
]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def run_command(cmd: List[str], check: bool = True, cwd: Optional[str] = None) -> subprocess.CompletedProcess:
    """Execute a shell command and return the result."""
    logger.debug("Running: %s", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, check=False, cwd=cwd)
    if check and result.returncode != 0:
        logger.error("Command failed: %s", " ".join(cmd))
        logger.error("stderr: %s", result.stderr.strip())
        raise RuntimeError(f"Command failed: {' '.join(cmd)}")
    return result


def file_hash(filepath: str) -> str:
    """Compute SHA-256 hash of a file."""
    sha256 = hashlib.sha256()
    try:
        with open(filepath, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256.update(chunk)
        return sha256.hexdigest()
    except (IOError, OSError) as e:
        logger.error("Cannot read file %s: %s", filepath, e)
        return ""


class DotfileConfig:
    """Manage the dotfile-sync configuration file."""

    def __init__(self, config_path: str):
        self.config_path = config_path
        self.data = self._load()

    def _load(self) -> Dict:
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                logger.warning("Failed to load config, using defaults: %s", e)
        return {
            "dotfiles": {},
            "last_sync": None,
            "hostname": None,
            "backup_count": 5,
            "custom_dotfiles": [],
        }

    def save(self):
        with open(self.config_path, "w") as f:
            json.dump(self.data, f, indent=2)

    def get_tracked_dotfiles(self) -> Dict[str, str]:
        return self.data.get("dotfiles", {})

    def add_dotfile(self, dotfile_path: str, source_path: str):
        self.data["dotfiles"][dotfile_path] = source_path
        self.data["hostname"] = self.data.get("hostname") or os.uname().nodename

    def remove_dotfile(self, dotfile_path: str):
        self.data["dotfiles"].pop(dotfile_path, None)

    def record_sync(self):
        self.data["last_sync"] = datetime.now().isoformat()


class DotfileManager:
    """Core logic for managing dotfiles with git version control and backups."""

    def __init__(self, base_dir: str = None):
        self.home = os.path.expanduser("~")
        self.base_dir = base_dir or os.path.join(self.home, DEFAULT_DOTFILES_REPO)
        self.backup_base = os.path.join(self.home, DEFAULT_BACKUP_DIR)
        self.config_path = os.path.join(self.base_dir, DEFAULT_CONFIG_FILE)
        self.config = DotfileConfig(self.config_path)
        self._ensure_directories()

    def _ensure_directories(self):
        os.makedirs(self.base_dir, exist_ok=True)
        os.makedirs(self.backup_base, exist_ok=True)
        if not os.path.exists(os.path.join(self.base_dir, ".git")):
            run_command(["git", "init"], cwd=self.base_dir)
            run_command(["git", "config", "user.email", "dotfile-sync@local"], cwd=self.base_dir)
            run_command(["git", "config", "user.name", "Dotfile Sync Manager"], cwd=self.base_dir)

    def discover_dotfiles(self) -> List[str]:
        """Scan the home directory for known dotfiles that actually exist."""
        found = []
        for dotfile in KNOWN_DOTFILES:
            full_path = os.path.join(self.home, dotfile)
            if os.path.exists(full_path):
                found.append(dotfile)
        custom = self.config.data.get("custom_dotfiles", [])
        for dotfile in custom:
            full_path = os.path.join(self.home, dotfile)
            if os.path.exists(full_path) and dotfile not in found:
                found.append(dotfile)
        return sorted(found)

    def backup_dotfiles(self):
        """Create timestamped backup of all tracked dotfiles."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_dir = os.path.join(self.backup_base, f"backup_{timestamp}")
        os.makedirs(backup_dir, exist_ok=True)

        tracked = self.config.get_tracked_dotfiles()
        if not tracked:
            logger.info("No dotfiles tracked. Nothing to backup.")
            return

        for dotfile_rel, _ in tracked.items():
            src = os.path.join(self.home, dotfile_rel)
            dst = os.path.join(backup_dir, dotfile_rel.replace("/", os.sep))
            dst_parent = os.path.dirname(dst)
            if not os.path.exists(dst_parent):
                os.makedirs(dst_parent, exist_ok=True)
            if os.path.isfile(src):
                shutil.copy2(src, dst)
                logger.info("Backed up: %s", dotfile_rel)
            else:
                logger.warning("Skipping missing file: %s", dotfile_rel)

        self._cleanup_old_backups()
        logger.info("Backup created at: %s", backup_dir)

    def _cleanup_old_backups(self):
        """Remove old backups beyond the configured backup count."""
        max_backups = self.config.data.get("backup_count", 5)
        backups = sorted(
            [d for d in os.listdir(self.backup_base) if d.startswith("backup_")],
            reverse=True,
        )
        if len(backups) > max_backups:
            for old_backup in backups[max_backups:]:
                old_path = os.path.join(self.backup_base, old_backup)
                shutil.rmtree(old_path)
                logger.info("Removed old backup: %s", old_backup)

    def add(self, dotfile_paths: List[str]):
        """Add dotfiles to tracking and copy them into the repo."""
        added = []
        for dotfile_rel in dotfile_paths:
            src = os.path.join(self.home, dotfile_rel)
            if not os.path.exists(src):
                logger.error("File not found: %s", src)
                continue

            repo_file_path = os.path.join(self.base_dir, dotfile_rel)
            repo_file_dir = os.path.dirname(repo_file_path)
            os.makedirs(repo_file_dir, exist_ok=True)
            shutil.copy2(src, repo_file_path)
            self.config.add_dotfile(dotfile_rel, repo_file_path)
            added.append(dotfile_rel)
            logger.info("Added: %s", dotfile_rel)

        if added:
            self.config.save()
            run_command(["git", "add", "-A"], cwd=self.base_dir)
            run_command(["git", "commit", "-m", f"Add dotfiles: {', '.join(added)}"], cwd=self.base_dir)

    def remove(self, dotfile_paths: List[str]):
        """Remove dotfiles from tracking."""
        removed = []
        for dotfile_rel in dotfile_paths:
            self.config.remove_dotfile(dotfile_rel)
            repo_file_path = os.path.join(self.base_dir, dotfile_rel)
            if os.path.exists(repo_file_path):
                os.remove(repo_file_path)
            removed.append(dotfile_rel)
            logger.info("Removed: %s", dotfile_rel)

        if removed:
            self.config.save()
            run_command(["git", "add", "-A"], cwd=self.base_dir)
            run_command(["git", "commit", "-m", f"Remove dotfiles: {', '.join(removed)}"], cwd=self.base_dir)

    def push(self, remote_url: str, remote_name: str = "origin"):
        """Add remote and push all changes."""
        remotes = run_command(["git", "remote", "-v"], cwd=self.base_dir).stdout
        if remote_name not in remotes:
            run_command(["git", "remote", "add", remote_name, remote_url], cwd=self.base_dir)
        else:
            run_command(["git", "remote", "set-url", remote_name, remote_url], cwd=self.base_dir)
        run_command(["git", "push", "-u", remote_name, "--all"], cwd=self.base_dir)
        run_command(["git", "push", "--tags"], cwd=self.base_dir)
        self.config.record_sync()
        self.config.save()
        logger.info("Pushed to remote: %s", remote_url)

    def pull(self, remote_url: str, remote_name: str = "origin"):
        """Clone or pull dotfiles from remote repo, then symlink to home."""
        if os.path.exists(os.path.join(self.base_dir, ".git")):
            run_command(["git", "pull", "--rebase"], cwd=self.base_dir)
        else:
            run_command(["git", "clone", remote_url, self.base_dir])

        self._apply_dotfiles()
        self.config.record_sync()
        self.config.save()

    def _apply_dotfiles(self):
        """Create symlinks from repo to home directory."""
        self.config = DotfileConfig(self.config_path)
        tracked = self.config.get_tracked_dotfiles()

        for dotfile_rel, repo_path in tracked.items():
            if not os.path.exists(repo_path):
                repo_path = os.path.join(self.base_dir, dotfile_rel)
            if not os.path.exists(repo_path):
                logger.warning("Repo file missing, skipping: %s", dotfile_rel)
                continue

            target = os.path.join(self.home, dotfile_rel)
            target_dir = os.path.dirname(target)
            os.makedirs(target_dir, exist_ok=True)

            if os.path.islink(target):
                os.unlink(target)
            elif os.path.exists(target):
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                backup = os.path.join(
                    self.backup_base, f"conflict_{timestamp}_{os.path.basename(dotfile_rel)}"
                )
                shutil.move(target, backup)
                logger.info("Existing file moved to backup: %s", backup)

            os.symlink(os.path.abspath(repo_path), target)
            logger.info("Linked: %s -> %s", dotfile_rel, repo_path)

    def status(self):
        """Show status of all tracked dotfiles."""
        tracked = self.config.get_tracked_dotfiles()
        if not tracked:
            logger.info("No dotfiles are currently tracked.")
            return

        logger.info("Tracked dotfiles (%d):", len(tracked))
        for dotfile_rel, repo_path in sorted(tracked.items()):
            home_path = os.path.join(self.home, dotfile_rel)
            home_hash = file_hash(home_path) if os.path.exists(home_path) else "MISSING"
            repo_hash = file_hash(repo_path) if os.path.exists(repo_path) else "MISSING"

            if home_hash == "MISSING":
                state = "MISSING (not in home)"
            elif repo_hash == "MISSING":
                state = "MISSING (not in repo)"
            elif home_hash == repo_hash:
                state = "IN SYNC"
            else:
                state = "MODIFIED"

            last_sync = self.config.data.get("last_sync", "never")
            logger.info("  %-40s %s", dotfile_rel, state)

        logger.info("Last sync: %s", self.config.data.get("last_sync", "never"))
        logger.info("Config: %s", self.config_path)

    def list_dotfiles(self):
        """List all discovered dotfiles in home directory."""
        discovered = self.discover_dotfiles()
        logger.info("Discovered dotfiles in %s (%d):", self.home, len(discovered))
        for df in discovered:
            path = os.path.join(self.home, df)
            size = os.path.getsize(path) if os.path.isfile(path) else 0
            logger.info("  %-45s (%d bytes)", df, size)

    def diff(self, dotfile_path: str):
        """Show diff between home and repo versions of a dotfile."""
        tracked = self.config.get_tracked_dotfiles()
        home_file = os.path.join(self.home, dotfile_path)
        repo_file = tracked.get(dotfile_path) or os.path.join(self.base_dir, dotfile_path)

        if not os.path.exists(home_file):
            logger.error("Home file not found: %s", home_file)
            return
        if not os.path.exists(repo_file):
            logger.error("Repo file not found: %s", repo_file)
            return

        result = run_command(
            ["diff", "-u", "--label", "repo/" + dotfile_path, repo_file,
             "--label", "home/" + dotfile_path, home_file],
            check=False,
        )
        if result.stdout:
            print(result.stdout)
        else:
            logger.info("No differences found for %s", dotfile_path)

    def history(self, dotfile_path: str = None, limit: int = 20):
        """Show git history for dotfiles or a specific dotfile."""
        cmd = ["git", "log", f"--max-count={limit}", "--oneline"]
        if dotfile_path:
            cmd.extend(["--", dotfile_path])
        result = run_command(cmd, cwd=self.base_dir)
        print(result.stdout.strip())

    def restore(self, dotfile_path: str, commit_ref: str = "HEAD"):
        """Restore a dotfile from a specific git commit."""
        repo_file = os.path.join(self.base_dir, dotfile_path)
        run_command(["git", "show", f"{commit_ref}:{dotfile_path}"], cwd=self.base_dir)
        result = run_command(
            ["git", "show", f"{commit_ref}:{dotfile_path}"],
            cwd=self.base_dir, check=False,
        )
        if result.returncode != 0:
            logger.error("Cannot restore %s at %s", dotfile_path, commit_ref)
            return

        with open(repo_file, "w") as f:
            f.write(result.stdout)

        self._apply_dotfiles()
        logger.info("Restored %s from %s", dotfile_path, commit_ref)


def main():
    parser = argparse.ArgumentParser(
        description="Dotfile Sync Manager - Keep dotfiles in sync with version control and backups.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s init                          Initialize the dotfile repo
  %(prog)s list                          Discover dotfiles in home
  %(prog)s add .vimrc .bashrc            Add dotfiles to tracking
  %(prog)s remove .vimrc                 Remove from tracking
  %(prog)s push https://github.com/user/dotfiles.git
  %(prog)s pull https://github.com/user/dotfiles.git
  %(prog)s backup                        Create backup of tracked dotfiles
  %(prog)s status                        Show sync status
  %(prog)s diff .bashrc                  Show diff between home and repo
  %(prog)s history                       Show git history
  %(prog)s restore .vimrc HEAD~1         Restore previous version
        """,
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    subparsers.add_parser("init", help="Initialize the dotfile sync repository")
    subparsers.add_parser("list", help="List discovered dotfiles in home directory")

    p_add = subparsers.add_parser("add", help="Add dotfiles to tracking")
    p_add.add_argument("files", nargs="+", help="Dotfile paths to add (e.g. .vimrc .bashrc)")

    p_rm = subparsers.add_parser("remove", help="Remove dotfiles from tracking")
    p_rm.add_argument("files", nargs="+", help="Dotfile paths to remove")

    p_push = subparsers.add_parser("push", help="Push dotfiles to a remote git repo")
    p_push.add_argument("remote", help="Remote git repository URL")
    p_push.add_argument("--remote-name", default="origin", help="Remote name (default: origin)")

    p_pull = subparsers.add_parser("pull", help="Pull dotfiles from a remote git repo")
    p_pull.add_argument("remote", help="Remote git repository URL")

    subparsers.add_parser("backup", help="Create backup of all tracked dotfiles")
    subparsers.add_parser("status", help="Show status of tracked dotfiles")

    p_diff = subparsers.add_parser("diff", help="Show diff for a dotfile")
    p_diff.add_argument("file", help="Dotfile path to diff")

    p_hist = subparsers.add_parser("history", help="Show git history")
    p_hist.add_argument("file", nargs="?", default=None, help="Optional: specific dotfile")
    p_hist.add_argument("--limit", type=int, default=20, help="Max commits to show")

    p_restore = subparsers.add_parser("restore", help="Restore a dotfile from git history")
    p_restore.add_argument("file", help="Dotfile path to restore")
    p_restore.add_argument("commit", nargs="?", default="HEAD", help="Git commit ref (default: HEAD)")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    mgr = DotfileManager()

    commands = {
        "init": lambda: logger.info("Initialized dotfile repo at %s", mgr.base_dir),
        "list": mgr.list_dotfiles,
        "backup": mgr.backup_dotfiles,
        "status": mgr.status,
        "add": lambda: mgr.add(args.files),
        "remove": lambda: mgr.remove(args.files),
        "push": lambda: mgr.push(args.remote, args.remote_name),
        "pull": lambda: mgr.pull(args.remote),
        "diff": lambda: mgr.diff(args.file),
        "history": lambda: mgr.history(args.file, args.limit),
        "restore": lambda: mgr.restore(args.file, args.commit),
    }

    handler = commands.get(args.command)
    if handler:
        handler()
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
