#!/usr/bin/env bash
# shellcheck disable=SC2034
iso_name="figment"
iso_label="FIGMENT"
iso_publisher="Figment Linux"
iso_application="Figment Linux"
iso_version="0.1.0"
install_dir="arch"
bootmodes=('uefi.systemd-boot')
pacman_conf="pacman.conf"
airootfs_image_type="squashfs"
airootfs_image_tool_options=('-comp' 'zstd' '-Xcompression-level' '15' '-b' '1M')
file_permissions=(["/etc/shadow"]="0:0:400")
