#!/usr/bin/env bash
# Complete installation of Pynab on a fresh Raspberry Pi OS Lite (Trixie),
# whatever the user name: run it as the user created with Raspberry Pi
# Imager (not root). Pynab goes in ~/pynab.
#
#   bash bootstrap.sh                      # keep the current host name
#   bash bootstrap.sh --hostname auto      # nabaztag, or nabaztag2, 3... if
#                                          # already taken on the network
#   bash bootstrap.sh --hostname nabaztag2 # this name
#   bash bootstrap.sh --makerfaire2018     # Maker Faire 2018 card
#
# Two phases, with a reboot in between (drivers):
#   1. packages, host name, code, drivers -> reboot
#   2. install.sh (continues by itself after the reboot, see the log in
#      /var/log/pynab-bootstrap.log), or run "bash bootstrap.sh" again.
#
# Repository and branch: PYNAB_REPO, PYNAB_BRANCH (environment).

set -euo pipefail

PYNAB_REPO=${PYNAB_REPO:-https://github.com/a-mnt/pynab.git}
PYNAB_BRANCH=${PYNAB_BRANCH:-trixie}
PYNAB_DIR=${PYNAB_DIR:-$HOME/pynab}
STATE_DIR=/var/lib/pynab-bootstrap
LOG=/var/log/pynab-bootstrap.log

hostname_arg=""
makerfaire_arg=""
while [ $# -gt 0 ]; do
  case "$1" in
    --hostname) hostname_arg="${2:-}"; shift 2 ;;
    --hostname=*) hostname_arg="${1#--hostname=}"; shift ;;
    --makerfaire2018) makerfaire_arg="--makerfaire2018"; shift ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

if [ "$(id -u)" -eq 0 ]; then
  echo "Please run this script as your regular user (with sudo), not root."
  exit 1
fi
if ! grep -q "Raspberry Pi" /proc/device-tree/model 2>/dev/null; then
  echo "This script installs Pynab on a Raspberry Pi."
  exit 1
fi

say() { printf '\n\033[1;35m=== %s\033[0m\n' "$*"; }

# --- Host name -----------------------------------------------------------

name_taken() {
  # Answers on the local network (mDNS) and is not this rabbit
  local ip
  ip=$(avahi-resolve-host-name -4 "$1.local" 2>/dev/null | awk '{print $2}')
  [ -n "${ip}" ] && ! hostname -I | tr ' ' '\n' | grep -qx "${ip}"
}

set_hostname() {
  local new=$1 old
  old=$(hostname)
  if ! [[ "${new}" =~ ^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$ ]]; then
    echo "Invalid host name: ${new} (lower case letters, digits, hyphens)"
    exit 1
  fi
  if [ "${new}" = "${old}" ]; then
    echo "Host name: ${new}"
    return
  fi
  sudo hostnamectl set-hostname "${new}"
  if grep -q "^127.0.1.1" /etc/hosts; then
    sudo sed -i -E "s/^127\.0\.1\.1\s.*/127.0.1.1\t${new}/" /etc/hosts
  else
    printf "127.0.1.1\t%s\n" "${new}" | sudo tee -a /etc/hosts >/dev/null
  fi
  sudo systemctl restart avahi-daemon 2>/dev/null || true
  echo "Host name: ${old} -> ${new}"
}

choose_hostname() {
  case "${hostname_arg}" in
    "") echo "Host name: $(hostname) (unchanged)" ;;
    auto)
      local candidate n=1
      candidate=nabaztag
      while name_taken "${candidate}"; do
        n=$((n + 1))
        candidate="nabaztag${n}"
      done
      set_hostname "${candidate}"
      ;;
    *)
      if name_taken "${hostname_arg}"; then
        echo "Warning: ${hostname_arg}.local is already used on the network;"
        echo "the rabbit will be published as ${hostname_arg}-2.local."
      fi
      set_hostname "${hostname_arg}"
      ;;
  esac
}

# --- Phase 1: packages, code, drivers -------------------------------------

phase1() {
  say "Updating the system"
  sudo apt-get update
  sudo DEBIAN_FRONTEND=noninteractive apt-get -y full-upgrade

  say "Installing packages"
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
    git gcc make device-tree-compiler swig \
    postgresql libpq-dev python3 python3-venv python3-dev gettext nginx \
    openssl libssl-dev libffi-dev libmpg123-dev libasound2-dev liblgpio-dev \
    alsa-utils xz-utils avahi-daemon avahi-utils logrotate
  # Compressed swap in memory, unless the system already has one
  if ! swapon --show=NAME --noheadings | grep -q zram; then
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y zram-tools
  fi

  say "Host name"
  choose_hostname

  say "Getting Pynab (${PYNAB_BRANCH})"
  if [ -d "${PYNAB_DIR}/.git" ]; then
    git -C "${PYNAB_DIR}" fetch origin
    git -C "${PYNAB_DIR}" checkout "${PYNAB_BRANCH}"
    git -C "${PYNAB_DIR}" pull --ff-only
  else
    git clone -b "${PYNAB_BRANCH}" "${PYNAB_REPO}" "${PYNAB_DIR}"
  fi

  say "Installing drivers (sound, ears, RFID/NFC)"
  bash "${PYNAB_DIR}/drivers/install.sh" ${makerfaire_arg}

  sudo mkdir -p "${STATE_DIR}"
  echo "${makerfaire_arg}" | sudo tee "${STATE_DIR}/phase1-done" >/dev/null

  # Continue after the reboot, if sudo works without a password (it does
  # for the user created with Raspberry Pi Imager)
  if sudo -n true 2>/dev/null; then
    say "Phase 2 will run by itself after the reboot"
    sudo tee /etc/systemd/system/pynab-bootstrap.service >/dev/null <<END
[Unit]
Description=Pynab installation, phase 2
After=network-online.target postgresql.service
Wants=network-online.target

[Service]
Type=oneshot
User=$(id -un)
Environment=HOME=${HOME}
Environment=PYNAB_DIR=${PYNAB_DIR}
ExecStart=/bin/bash ${PYNAB_DIR}/bootstrap.sh
StandardOutput=append:${LOG}
StandardError=append:${LOG}
TimeoutStartSec=infinity

[Install]
WantedBy=multi-user.target
END
    sudo touch "${LOG}"
    sudo chown "$(id -un)" "${LOG}"
    sudo systemctl enable pynab-bootstrap.service
    echo "Follow it with: tail -f ${LOG}"
  else
    echo "After the reboot, run again: bash ${PYNAB_DIR}/bootstrap.sh"
  fi

  say "Rebooting in 10 s (Ctrl-C to cancel)"
  sleep 10
  sudo reboot
}

# --- Phase 2: Pynab ----------------------------------------------------------

phase2() {
  makerfaire_arg=$(cat "${STATE_DIR}/phase1-done")
  cd "${PYNAB_DIR}"

  if [ -z "${makerfaire_arg}" ] && ! sudo aplay -L 2>/dev/null | grep -q tagtagtagsound; then
    echo "The sound card is not detected (tagtagtagsound): check the drivers"
    echo "(bash drivers/install.sh, then reboot)."
    exit 1
  fi

  say "Installing Pynab"
  bash install.sh ${makerfaire_arg}

  sudo systemctl disable pynab-bootstrap.service 2>/dev/null || true
  sudo rm -f /etc/systemd/system/pynab-bootstrap.service
  sudo rm -rf "${STATE_DIR}"

  say "Done: http://$(hostname).local/"
}

if [ -f "${STATE_DIR}/phase1-done" ]; then
  phase2
else
  phase1
fi
