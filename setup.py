from setuptools import find_packages, setup


package_name = "obd2_reader"


setup(
    name=package_name,
    version="0.1.0",
    packages=find_packages(where="src"),
    package_dir={"": "src"},
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{package_name}"]),
        (f"share/{package_name}", ["package.xml"]),
    ],
    include_package_data=True,
    install_requires=["python-can>=4.3.0"],
    zip_safe=True,
    maintainer="Shunsuke Miura",
    maintainer_email="shunsuke.miura@miur.tech",
    description="Python OBD2/CAN data reader for vehicle speed and RPM polling.",
    license="MIT",
    entry_points={
        "console_scripts": [
            "obd2_data_reader = obd2_reader.reader:main",
        ],
    },
)
