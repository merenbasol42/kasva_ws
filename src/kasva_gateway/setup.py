from os import walk
from os.path import isfile

from setuptools import find_packages, setup

package_name = 'kasva_gateway'


def web_files():
    """Arayüzün klasörleri ve dosyaları."""
    for folder, _, names in walk('web'):
        files = [f'{folder}/{name}' for name in names]
        # --symlink-install, taşınan dosyaların kopuk kısayollarını build/ içinde bırakır
        yield f'share/{package_name}/{folder}', [file for file in files if isfile(file)]


setup(
    name=package_name,
    version='1.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        *web_files(),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Mustafa Eren BAŞOL',
    maintainer_email='merenbasol@gmail.com',
    description='Arayüz cihazlarının robota ağdan bağlandığı düğüm',
    license='MIT',
    extras_require={'test': ['pytest']},
    entry_points={
        'console_scripts': [
            'gateway = kasva_gateway.main:main',
        ],
    },
)
