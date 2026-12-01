#!/usr/bin/env bash
# ==============================================================================
# setup_remote_blender.sh
# ==============================================================================
# Automated setup of headless Blender 3D engine on Ubuntu (x86_64 or aarch64/ARM64)
# for Oracle Cloud remote worker nodes.
# ==============================================================================

set -e

echo "🚀 [Setup Remote Blender] Detecting system architecture..."
ARCH=$(uname -m)
echo "Arch: $ARCH"

# Update apt repositories
sudo apt-get update -y

# Install Blender and OpenGL / Mesa software rasterizer dependencies
echo "📦 [Setup Remote Blender] Installing Blender and Mesa dependencies..."
sudo apt-get install -y \
    blender \
    libglu1-mesa \
    libsm6 \
    libxrender1 \
    libxcursor1 \
    libxi6 \
    libxinerama1 \
    libxrandr2 \
    libxxf86vm1 \
    mesa-utils \
    xvfb

echo "🧪 [Setup Remote Blender] Verifying Blender installation..."
blender --background --python-expr "import bpy; print('✅ Remote Blender operational:', bpy.app.version_string)"

echo "🎉 [Setup Remote Blender] Headless Blender setup successfully completed!"
