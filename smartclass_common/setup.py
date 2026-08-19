"""
Setup script for smartclass_common package
"""

from setuptools import find_packages, setup

with open("README.md", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="smartclass-common",
    version="1.1.0",
    author="SmartClass Team",
    author_email="dev@smartclass.edu",
    description="Shared utilities for SmartClass Attendance System agents",
    long_description=long_description,
    long_description_content_type="text/markdown",
    packages=["smartclass_common"],
    package_dir={"smartclass_common": "."},
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.11",
    ],
    python_requires=">=3.11",
    install_requires=[
        "faiss-cpu>=1.7.4",
        "numpy>=1.26.0",
        "cryptography>=42.0.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "black>=23.0.0",
            "flake8>=6.0.0",
        ],
    },
)
