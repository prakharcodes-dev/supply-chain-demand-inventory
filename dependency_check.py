from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import sys

from pip._vendor.packaging.requirements import Requirement


requirements = Path(__file__).with_name("requirements.txt")
missing = []
for line in requirements.read_text(encoding="utf-8").splitlines():
    item = line.strip()
    if not item or item.startswith("#"):
        continue
    requirement = Requirement(item)
    try:
        installed = version(requirement.name)
    except PackageNotFoundError:
        missing.append(requirement.name)
        continue
    if requirement.specifier and not requirement.specifier.contains(installed, prereleases=True):
        missing.append(f"{requirement.name}{requirement.specifier}")

if missing:
    print("Dependencies need repair: " + ", ".join(missing))
    sys.exit(1)
