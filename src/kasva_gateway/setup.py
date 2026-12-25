from glob import glob

from setuptools import find_packages, setup

package_name = 'kasva_gateway'

setup(
    name=package_name,
    version='1.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/web', glob('web/*.*')),
        ('share/' + package_name + '/web/lang', glob('web/lang/*')),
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
