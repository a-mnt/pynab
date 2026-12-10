#!/usr/bin/env bash
# First installation of the TagTagTag drivers (sound, ears, RFID/NFC) on a
# fresh Raspberry Pi OS, with Pynab's patches for recent kernels
# (drivers/*.patch). Run it before install.sh, then reboot.
#
#   bash drivers/install.sh            # 2019 (Ulule) card
#   bash drivers/install.sh --makerfaire2018
#
# Updates are then done by install.sh --upgrade (web interface).

set -euo pipefail

makerfaire2018=0
if [ "${1:-}" == "--makerfaire2018" ]; then
  makerfaire2018=1
fi

if [ "$USER" == "root" ]; then
  echo "Please run this script as a regular user with sudo privileges"
  exit 1
fi

root_dir=$(cd "$(dirname "$0")/.." && pwd)
inst_dir=$(dirname "${root_dir}")

if [ -f /boot/firmware/config.txt ]; then
  boot_config=/boot/firmware/config.txt
else
  boot_config=/boot/config.txt
fi

# Kernel headers, to build the drivers
if [ ! -d "/lib/modules/$(uname -r)/build" ]; then
  flavour=$(uname -r | sed -E 's/.*-rpi-//')
  echo "Installing kernel headers"
  sudo apt-get install -y "linux-headers-rpi-${flavour}" \
    || sudo apt-get install -y "linux-headers-$(uname -r)"
fi

# install_driver NAME URL [BRANCH]
install_driver() {
  name=$1
  url=$2
  branch=${3:-}
  dir="${inst_dir}/${name}"
  if [ ! -d "${dir}" ]; then
    if [ -n "${branch}" ]; then
      git clone -b "${branch}" "${url}" "${dir}"
    else
      git clone "${url}" "${dir}"
    fi
  fi
  cd "${dir}"
  git checkout -q -- .
  patch_file="${root_dir}/drivers/${name}.patch"
  if [ -f "${patch_file}" ]; then
    if git apply --check "${patch_file}" 2>/dev/null; then
      echo "Applying Pynab patch to ${name}"
      git apply "${patch_file}"
    else
      echo "Pynab patch does not apply to ${name} (fixed upstream?), building as is"
    fi
  fi
  for build in /lib/modules/*/build; do
    kernel=$(basename "$(dirname "${build}")")
    echo "Building ${name} for kernel ${kernel}"
    make KERNELRELEASE="${kernel}"
    sudo make install KERNELRELEASE="${kernel}"
    make clean KERNELRELEASE="${kernel}"
  done
}

if [ ${makerfaire2018} -eq 0 ]; then
  install_driver wm8960 https://github.com/pguyot/wm8960 tagtagtag-sound
else
  echo "Maker Faire 2018 card: configure the HiFiBerry driver, see README.md"
fi
install_driver tagtagtag-ears https://github.com/pguyot/tagtagtag-ears
install_driver cr14 https://github.com/pguyot/cr14
install_driver st25r391x https://github.com/pguyot/st25r391x
# st25r391x conflicts with cr14: nabboot enables the one matching the card
sudo sed "${boot_config}" -i -e "s/^dtoverlay=st25r391x/#dtoverlay=st25r391x/"
grep -q -E "^i2c-dev" /etc/modules || printf "i2c-dev\n" | sudo tee -a /etc/modules

echo
echo "Drivers installed. Please reboot, then run: bash install.sh"
