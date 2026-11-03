#!/usr/bin/env python3
"""Make 1200x630 link-preview cards in assets/og/. Needs Pillow and the
JetBrains Mono + DejaVu fonts. Run by hand after adding a project or
changing a title; the PNGs are committed, so CI does not need Pillow.

Usage:  python3 scripts/make_og.py
"""
import os
import textwrap

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "og")

CARDS = {
    # slug: (title, subtitle)
    "home": ("Chris McGale", "State estimation, FPGA signal processing and autonomy for drones and ground robots"),
    "about": ("About", "From senior data engineering to robotics"),
    "rinnegan": ("Rinnegan", "GPS-denied multi-agent SLAM on Kimera-VIO, with cross-agent detection relay"),
    "doppelgan": ("Doppelgan", "2.4 GHz FMCW radar with range-Doppler and CFAR on an ECP5 FPGA"),
    "pursuit-evasion": ("BT defender/attacker sim", "Behaviour trees vs learned policies in MuJoCo air-defence games"),
    "seven-inch-quad": ("7-inch autonomous quad", "ArduPilot, Raspberry Pi 5, OAK-D"),
    "carpark": ("CarPark", "Nonlinear control of an RC car with overhead vision"),
    "submersivity": ("Submersivity", "ESP32 submersible, YOLOv8 garbage detection and AR diver guidance (IEEE ICMA)"),
    "drone-gate-navigation": ("Gate navigation", "Informed RRT* and B-spline trajectories flown on a Crazyflie under Vicon"),
    "quadrotor-control": ("Quadrotor control", "PD, LQR and MPC compared; target localization; stereo visual odometry"),
    "fixed-wing-uav": ("Fixed-wing UAV", "Arctic patroller: propulsion trade study, XFLR5, 6-DoF Simulink mission"),
    "multirotor-uav": ("Multirotor UAV", "Newton-Euler dynamics, cascaded control and power modelling in Simulink"),
    "rook-flight-controller": ("Rook", "STM32H743 flight controller for a 7-inch 6S quad"),
    "kickbox-coach": ("Kickbox coach", "nRF52832 BLE IMU pod for measuring strikes"),
    "openscribe": ("OpenScribe", "ESP32-S3 voice recorder with a self-hosted transcription pipeline"),
    "air-quality-node": ("AQI node", "Indoor air-quality monitor with an enclosure checked in OpenFOAM"),
    "voron-24": ("Voron 2.4", "Self-built CoreXY printer running Klipper"),
}

PAPER, INK, SOFT, LINE, AMBER = "#f3eee3", "#201c14", "#5f584a", "#e3dccb", "#c47b0a"
F = "/usr/share/fonts/truetype"
mono_xb = ImageFont.truetype(f"{F}/jetbrains-mono/JetBrainsMono-ExtraBold.ttf", 76)
mono_b = ImageFont.truetype(f"{F}/jetbrains-mono/JetBrainsMono-Bold.ttf", 30)
sans = ImageFont.truetype(f"{F}/dejavu/DejaVuSans.ttf", 36)


def card(slug, title, sub):
    im = Image.new("RGB", (1200, 630), PAPER)
    d = ImageDraw.Draw(im)
    for x in range(0, 1200, 32):
        d.line([(x, 0), (x, 630)], fill=LINE)
    for y in range(0, 630, 32):
        d.line([(0, y), (1200, y)], fill=LINE)
    d.rectangle([0, 0, 1200, 10], fill=AMBER)
    d.text((80, 70), "mcgale", font=mono_b, fill=INK)
    d.text((80 + d.textlength("mcgale", font=mono_b), 70), ".dev", font=mono_b, fill=AMBER)
    y = 200
    size = 76
    font = mono_xb
    while d.textlength(title, font=font) > 1040 and size > 40:
        size -= 4
        font = ImageFont.truetype(f"{F}/jetbrains-mono/JetBrainsMono-ExtraBold.ttf", size)
    d.text((80, y), title, font=font, fill=INK)
    y += size + 40
    for line in textwrap.wrap(sub, 48):
        d.text((80, y), line, font=sans, fill=SOFT)
        y += 50
    d.line([(80, 540), (1120, 540)], fill=INK, width=2)
    d.text((80, 556), "Chris McGale · robotics · embedded systems", font=mono_b, fill=SOFT)
    im.save(os.path.join(OUT, f"{slug}.png"), optimize=True)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for slug, (t, s) in CARDS.items():
        card(slug, t, s)
    print(f"wrote {len(CARDS)} cards to {os.path.relpath(OUT, ROOT)}/")
