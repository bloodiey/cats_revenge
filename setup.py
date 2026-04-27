import subprocess
import sys
def install_package(package_name):
    """
    Installs a Python package using pip via subprocess.
    """
    try:
        print(f"Attempting to install {package_name}...")
        # Use sys.executable to ensure the correct python interpreter is used
        subprocess.check_call([sys.executable, "-m", "pip", "install", package_name])
        print(f"Successfully installed {package_name}")
    except subprocess.CalledProcessError as e:
        print(f"Failed to install {package_name}: {e}")
# List of packages to install
packages = ["pygame-ce", "pillow", "audioop-lts"]
for package in packages:
    install_package(package)
print("All specified packages have been processed.")
