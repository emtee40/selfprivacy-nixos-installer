from setuptools import setup, find_packages

setup(
    name="selfprivacy_installer",
    version="0.0.1",
    packages=find_packages(),
    scripts=[
        "selfprivacy_installer/app.py",
    ],
)
