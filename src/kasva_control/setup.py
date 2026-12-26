from setuptools import find_packages, setup

package_name = 'kasva_control'

setup(
    name=package_name,
    version='1.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Mustafa Eren BAŞOL',
    maintainer_email='merenbasol@gmail.com',
    description='Görev yürütme, raf taşıma ve otomatik harita tarama',
    license='MIT',
    extras_require={'test': ['pytest']},
    entry_points={
        'console_scripts': [
            'mission_runner = kasva_control.mission_runner:main',
            'scan_filter = kasva_control.scan_filter:main',
        ],
    },
)
