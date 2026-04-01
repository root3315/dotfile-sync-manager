# Dotfile Sync Manager

Keep your dotfiles in sync across machines with version control and backups.

## Features

- **Automatic Discovery**: Scans your home directory for 30+ known dotfile locations
- **Git Version Control**: Every change is tracked and committed automatically
- **Remote Sync**: Push to and pull from any Git remote (GitHub, GitLab, Gitea, etc.)
- **Backups**: Timestamped backups with automatic rotation (configurable count)
- **Symlink Management**: Safely links repo files into your home directory
- **Conflict Handling**: Existing files are moved to backup before linking
- **Diff & History**: Compare versions and browse commit history per dotfile
- **Restore**: Recover any dotfile from any point in Git history

## Installation

No installation required. Just clone or copy the script and run it with Python 3.6+.

```bash
git clone https://github.com/yourusername/dotfile-sync-manager.git
cd dotfile-sync-manager
```

## Quick Start

```bash
# Initialize the local dotfile repository
python3 dotfile_sync_manager.py init

# Discover available dotfiles on your system
python3 dotfile_sync_manager.py list

# Add specific dotfiles to tracking
python3 dotfile_sync_manager.py add .vimrc .bashrc .tmux.conf

# Check sync status
python3 dotfile_sync_manager.py status

# Push to a remote repository (e.g., GitHub)
python3 dotfile_sync_manager.py push git@github.com:yourusername/dotfiles.git

# On another machine, pull and apply dotfiles
python3 dotfile_sync_manager.py pull git@github.com:yourusername/dotfiles.git

# Create a manual backup
python3 dotfile_sync_manager.py backup
```

## Commands

| Command | Description |
|---------|-------------|
| `init` | Initialize the dotfile sync repository |
| `list` | List discovered dotfiles in home directory |
| `add <files...>` | Add dotfiles to tracking |
| `remove <files...>` | Remove dotfiles from tracking |
| `push <remote-url>` | Push dotfiles to a remote Git repository |
| `pull <remote-url>` | Pull dotfiles from a remote Git repository and apply symlinks |
| `backup` | Create a timestamped backup of all tracked dotfiles |
| `status` | Show sync status of all tracked dotfiles |
| `diff <file>` | Show diff between home and repo versions |
| `history [file] [--limit N]` | Show Git history (optionally for a specific file) |
| `restore <file> [commit]` | Restore a dotfile from a specific Git commit |

## Architecture

```
~/
├── .dotfiles-repo/          # Git repository storing dotfile copies
│   ├── .git/
│   ├── .dotfiles-config.json # Tracking configuration
│   ├── .vimrc
│   ├── .bashrc
│   └── .tmux.conf
├── .dotfiles-backups/       # Timestamped backups
│   ├── backup_20260414_103022/
│   └── backup_20260414_104500/
├── .vimrc -> ~/.dotfiles-repo/.vimrc        # Symlink
├── .bashrc -> ~/.dotfiles-repo/.bashrc      # Symlink
└── .tmux.conf -> ~/.dotfiles-repo/.tmux.conf # Symlink
```

## Configuration

The `.dotfiles-config.json` file in the repo directory tracks:

- `dotfiles`: Map of relative dotfile paths to their repo storage paths
- `last_sync`: Timestamp of the last successful sync
- `hostname`: Machine hostname where config was initialized
- `backup_count`: Maximum number of backups to retain (default: 5)
- `custom_dotfiles`: Additional dotfile paths to discover

## Supported Dotfiles

The manager automatically discovers these files if present in your home directory:

`.bashrc`, `.zshrc`, `.vimrc`, `.tmux.conf`, `.gitconfig`, `.gitignore_global`,
`.inputrc`, `.profile`, `.bash_profile`, `.zshenv`, `.zshprofile`, `.zshlogin`,
`.zshlogout`, `.config/nvim/init.vim`, `.config/nvim/init.lua`,
`.config/htop/htoprc`, `.config/alacritty/alacritty.yml`,
`.config/alacritty/alacritty.toml`, `.config/kitty/kitty.conf`, `.Xresources`,
`.xinitrc`, `.xsession`, `.emacs`, `.spacemacs`, `.doom.d/init.el`,
`.config/fish/config.fish`, `.ssh/config`,
`.local/share/applications/mimeapps.list`, `.p10k.zsh`, `.config/starship.toml`,
`.wgetrc`, `.curlrc`

Additional custom dotfiles can be added via the `custom_dotfiles` config key.

## Requirements

- Python 3.6+
- Git 2.0+

No external Python packages required.

## License

MIT
