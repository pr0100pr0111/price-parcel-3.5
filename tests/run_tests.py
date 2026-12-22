"""Run from the root of the repository."""
import subprocess
import sys

subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-v'],check=True)
subprocess.run([sys.executable,'-m','unittest','-v','parcel_a_tests'],cwd='Parcel_A',check=True)
subprocess.run([sys.executable,'tests/dashboard_smoke.py'],check=True)
